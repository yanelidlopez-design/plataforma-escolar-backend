from django.core.management.base import BaseCommand, CommandError

from apps.core.demo import DemoUserConfigurationError, ensure_demo_user


class Command(BaseCommand):
    help = 'Crea o actualiza de forma idempotente el usuario de modo exhibición.'

    def handle(self, *args, **options):
        try:
            usuario = ensure_demo_user(reactivate=True)
        except DemoUserConfigurationError as exc:
            raise CommandError(str(exc)) from exc

        self.stdout.write(
            self.style.SUCCESS(
                f'Usuario de exhibición listo: {usuario.nombre_usuario} (rol demo).'
            )
        )
