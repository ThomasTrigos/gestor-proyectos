from django.core.management.base import BaseCommand
from apps.core.models import BloqueoSeguridad
from apps.core.services.security_jail_service import (
    desbloquear_registro,
    desbloquear_todos_activos,
)


class Command(BaseCommand):
    help = 'Desbloquea una dirección IP / cuenta específica o todos los bloqueos activos de Fail2Ban.'

    def add_arguments(self, parser):
        parser.add_argument('objetivo', nargs='?', help='IP o nombre de usuario/email a desbloquear.')
        parser.add_argument('--all', action='store_true', help='Desbloquea todos los bloqueos activos.')

    def handle(self, *args, **options):
        if options.get('all'):
            total = desbloquear_todos_activos()
            self.stdout.write(self.style.SUCCESS(f'Se desbloquearon {total} registro(s) activo(s).'))
            return

        objetivo = (options.get('objetivo') or '').strip()
        if not objetivo:
            self.stderr.write('Indique una IP/usuario o utilice --all.')
            return

        qs = BloqueoSeguridad.objects.filter(activo=True)
        coincidencias = list(
            qs.filter(ip_address=objetivo) | qs.filter(identificador__iexact=objetivo)
        )
        for b in coincidencias:
            desbloquear_registro(b)

        self.stdout.write(
            self.style.SUCCESS(f'Se desbloquearon {len(coincidencias)} bloqueo(s) para "{objetivo}".')
        )
