from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.db import IntegrityError, transaction

from .models import Usuarios


class DemoUserConfigurationError(Exception):
    """La cuenta demo existente no puede usarse de forma segura."""


def ensure_demo_user(*, reactivate=False):
    password = settings.DEMO_USER_PASSWORD
    email = settings.DEMO_USER_EMAIL
    if not password or not email:
        raise DemoUserConfigurationError(
            'DEMO_USER_PASSWORD y DEMO_USER_EMAIL deben tener valores.'
        )

    try:
        with transaction.atomic():
            usuario = Usuarios.objects.select_for_update().filter(
                nombre_usuario='demo',
            ).first()
            if usuario is None:
                if Usuarios.objects.filter(email=email).exists():
                    raise DemoUserConfigurationError(
                        'DEMO_USER_EMAIL ya está asociado a otro usuario.'
                    )
                return Usuarios.objects.create(
                    nombre_usuario='demo',
                    clave_hash=make_password(password),
                    email=email,
                    rol='demo',
                    activo=True,
                )

            if usuario.rol != 'demo':
                raise DemoUserConfigurationError(
                    'El usuario demo ya existe con un rol diferente.'
                )

            campos_actualizados = []
            if not usuario.check_password(password):
                usuario.clave_hash = make_password(password)
                campos_actualizados.append('clave_hash')
            if reactivate and not usuario.activo:
                usuario.activo = True
                campos_actualizados.append('activo')
            if campos_actualizados:
                usuario.save(update_fields=campos_actualizados)
            return usuario
    except IntegrityError as exc:
        raise DemoUserConfigurationError(
            'No se pudo crear el usuario demo por un conflicto de datos.'
        ) from exc
