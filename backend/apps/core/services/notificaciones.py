"""Servicios de notificaciones para el módulo core.

Responsabilidad única: manejar el envío de correos de notificación
desacoplado de las vistas y serializadores. Soporta dos canales:
1. Webhook HTTPS (Google Apps Script) en Railway (puerto 443).
2. Django send_mail como respaldo para pruebas y desarrollo.
"""

import json
import logging
import threading
import urllib.request
from urllib.error import URLError, HTTPError

from django.conf import settings
from django.core.mail import send_mail

logger = logging.getLogger(__name__)


def enviar_correo_sistema(destinatario, asunto, cuerpo_texto):
    """Envía un correo electrónico usando el canal disponible.

    Modo Webhook HTTPS: Si EMAIL_WEBHOOK_URL está configurado, realiza un POST
    con Content-Type: application/json a esa URL usando urllib.request.
    Google Apps Script puede devolver 302 al ejecutar doPost; urllib lo sigue
    automáticamente.

    Modo Respaldo: Si EMAIL_WEBHOOK_URL está vacío, usa django.core.mail.send_mail
    para que mail.outbox siga funcionando en pruebas unitarias.

    Cualquier excepción se registra y no se relanza, para que el envío de correo
    nunca interrumpa el flujo principal.

    Args:
        destinatario: Dirección de correo del destinatario.
        asunto: Asunto del correo.
        cuerpo_texto: Cuerpo del correo en texto plano.
    """
    webhook_url = settings.EMAIL_WEBHOOK_URL
    if webhook_url:
        _enviar_via_webhook(webhook_url, destinatario, asunto, cuerpo_texto)
    else:
        _enviar_via_django(destinatario, asunto, cuerpo_texto)


def _enviar_via_webhook(webhook_url, destinatario, asunto, cuerpo_texto):
    """Envía el correo mediante webhook HTTPS (Google Apps Script)."""
    payload = json.dumps({
        'secret': settings.EMAIL_WEBHOOK_SECRET,
        'to': destinatario,
        'subject': asunto,
        'body': cuerpo_texto,
    }).encode('utf-8')

    req = urllib.request.Request(
        webhook_url,
        data=payload,
        headers={
            'Content-Type': 'application/json',
            'Accept': 'application/json',
        },
        method='POST',
    )

    try:
        with urllib.request.urlopen(
            req,
            timeout=settings.EMAIL_TIMEOUT,
        ) as response:
            response.read()
    except (URLError, HTTPError, OSError, ValueError) as exc:
        logger.exception(
            'Error al enviar correo vía webhook HTTPS a %s: %s',
            destinatario,
            exc,
        )
    except Exception:
        logger.exception(
            'Error inesperado al enviar correo vía webhook HTTPS a %s',
            destinatario,
        )


def _enviar_via_django(destinatario, asunto, cuerpo_texto):
    """Envía el correo usando Django send_mail (modo pruebas/desarrollo)."""
    remitente = settings.DEFAULT_FROM_EMAIL or settings.EMAIL_HOST_USER
    try:
        send_mail(
            asunto,
            cuerpo_texto,
            remitente,
            [destinatario],
            fail_silently=False,
        )
    except Exception:
        logger.exception(
            'Error al enviar correo vía Django send_mail a %s',
            destinatario,
        )


def notificar_nuevo_ticket_buzon(ticket):
    """Envía una notificación por correo al crear un nuevo ticket de BuzonSoporte.

    El envío se ejecuta en segundo plano (hilo daemon) para evitar WORKER TIMEOUT
    en Gunicorn. Cualquier error se registra y no se relanza, para que nunca
    interrumpa el guardado del ticket ni devuelva 500.

    Args:
        ticket: Instancia de BuzonSoporte recién creada.
    """
    if not settings.EMAIL_HOST_USER and not settings.EMAIL_WEBHOOK_URL:
        return

    destinatario = settings.EMAIL_HOST_USER or settings.EMAIL_WEBHOOK_URL
    remitente = settings.DEFAULT_FROM_EMAIL or settings.EMAIL_HOST_USER

    usuario_nombre = (
        ticket.usuario.nombre_usuario if ticket.usuario else 'Anónimo / Público'
    )
    url_origen = ticket.url_origen or 'No especificada'

    asunto = (
        f'[G.A.A.E. Soporte - Ticket #{ticket.id_buzon}] '
        f'({ticket.tipo}) {ticket.asunto}'
    )

    cuerpo = (
        'Se ha registrado un nuevo ticket en el Buzón y Soporte de Gestión Académica y Administrativa Escolar.\n'
        '\n'
        '============================================================\n'
        'DETALLES DEL TICKET\n'
        '============================================================\n'
        f'• Ticket ID:   #{ticket.id_buzon}\n'
        f'• Tipo:        {ticket.tipo}\n'
        f'• Usuario:     {usuario_nombre}\n'
        f'• Fecha:       {ticket.fecha_creacion.strftime("%d/%m/%Y %I:%M %p")}\n'
        f'• URL Origen:  {url_origen}\n'
        '\n'
        '------------------------------------------------------------\n'
        'ASUNTO:\n'
        f'{ticket.asunto}\n'
        '\n'
        'DESCRIPCIÓN:\n'
        f'{ticket.descripcion}\n'
    )

    if ticket.traza_error:
        cuerpo += (
            '\n'
            '[Si es un ERROR_SISTEMA, aparecería aquí abajo:]\n'
            'TRAZA TÉCNICA (Primeros 1000 caracteres):\n'
            f'{ticket.traza_error[:1000]}\n'
        )

    cuerpo += (
        '\n============================================================\n'
        'Puedes gestionar y responder este ticket desde el panel administrativo.\n'
    )

    def _disparar():
        try:
            enviar_correo_sistema(destinatario, asunto, cuerpo)
        except Exception:
            logger.exception(
                'Error al enviar notificación de nuevo ticket de BuzonSoporte '
                f'(ticket #{ticket.id_buzon})'
            )

    threading.Thread(target=_disparar, daemon=True).start()
