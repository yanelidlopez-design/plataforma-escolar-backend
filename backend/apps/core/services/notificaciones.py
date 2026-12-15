"""Servicios de notificaciones para el módulo core.

Responsabilidad única: manejar el envío de correos de notificación
desacoplado de las vistas y serializadores.
"""

import logging

from django.conf import settings
from django.core.mail import send_mail

logger = logging.getLogger(__name__)


def notificar_nuevo_ticket_buzon(ticket):
    """Envía una notificación por correo al crear un nuevo ticket de BuzonSoporte.

    Si no hay EMAIL_HOST_USER configurado, retorna sin hacer nada para evitar
    fallos en entornos sin SMTP. Cualquier error de envío se registra y no se
    relanza, para que nunca interrumpa el guardado del ticket ni devuelva 500.

    Args:
        ticket: Instancia de BuzonSoporte recién creada.
    """
    if not settings.EMAIL_HOST_USER:
        return

    destinatario = settings.EMAIL_HOST_USER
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

    try:
        send_mail(
            asunto,
            cuerpo,
            remitente,
            [destinatario],
            fail_silently=False,
        )
    except Exception:
        logger.exception(
            'Error al enviar notificación de nuevo ticket de BuzonSoporte '
            f'(ticket #{ticket.id_buzon})'
        )
