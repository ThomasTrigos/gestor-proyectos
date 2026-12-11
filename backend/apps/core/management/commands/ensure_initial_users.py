from datetime import timedelta
from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from django.utils import timezone
from apps.personal.models import Personal


CUENTAS_BASE = [
    {
        'username': 'admin',
        'email': 'admin@gestor.com',
        'password': 'admin1234',
        'first_name': 'Admin',
        'last_name': 'General',
        'cargo': 'Administrador del Sistema',
        'rol': 'RRHH',
        'telefono': '+54 11 5000-0001',
        'is_superuser': True,
        'is_staff': True,
        'dias_antiguedad': 500,
    },
    {
        'username': 'rrhh',
        'email': 'rrhh@empresa.com',
        'password': 'rrhh1234',
        'first_name': 'Valeria',
        'last_name': 'Martínez',
        'cargo': 'Líder de RRHH y Operaciones',
        'rol': 'RRHH',
        'telefono': '+54 11 5000-0002',
        'is_superuser': False,
        'is_staff': False,
        'dias_antiguedad': 365,
    },
    {
        'username': 'gerente',
        'email': 'gerente@empresa.com',
        'password': 'gerente1234',
        'first_name': 'Esteban',
        'last_name': 'Gómez',
        'cargo': 'Director de Operaciones',
        'rol': 'GERENTE',
        'telefono': '+54 11 5000-0003',
        'is_superuser': False,
        'is_staff': False,
        'dias_antiguedad': 400,
    },
    {
        'username': 'pedro.dev',
        'email': 'pedro.dev@empresa.com',
        'password': 'pedro1234',
        'first_name': 'Pedro',
        'last_name': 'Sánchez',
        'cargo': 'Líder Técnico Fullstack',
        'rol': 'EMPLEADO',
        'telefono': '+54 11 5000-0004',
        'is_superuser': False,
        'is_staff': False,
        'dias_antiguedad': 250,
    },
    {
        'username': 'lucia.dev',
        'email': 'lucia.dev@empresa.com',
        'password': 'lucia1234',
        'first_name': 'Lucía',
        'last_name': 'Fernández',
        'cargo': 'Frontend React Specialist',
        'rol': 'EMPLEADO',
        'telefono': '+54 11 5000-0005',
        'is_superuser': False,
        'is_staff': False,
        'dias_antiguedad': 180,
    },
    {
        'username': 'tomas.dev',
        'email': 'tomas.dev@empresa.com',
        'password': 'tomas1234',
        'first_name': 'Tomás',
        'last_name': 'Navarro',
        'cargo': 'DevOps & Cloud Engineer',
        'rol': 'EMPLEADO',
        'telefono': '+54 11 5000-0006',
        'is_superuser': False,
        'is_staff': False,
        'dias_antiguedad': 120,
    },
]


class Command(BaseCommand):
    help = (
        'Garantiza de forma NO destructiva que las cuentas iniciales existan si la base '
        'de datos está recién creada/vacía, o sincroniza sus contraseñas con --reset-passwords.'
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--reset-passwords',
            action='store_true',
            help='Restablece explícitamente las contraseñas y estado activo de las 6 cuentas base sin borrar datos.',
        )

    def handle(self, *args, **options):
        reset_passwords = options.get('reset_passwords', False)
        db_vacia = not User.objects.exists()

        if not db_vacia and not reset_passwords:
            self.stdout.write(
                self.style.SUCCESS(
                    f'Base de datos ya cuenta con {User.objects.count()} usuario(s); no se alteran credenciales existentes.'
                )
            )
            return

        today = timezone.now().date()
        creados = 0
        actualizados = 0

        for item in CUENTAS_BASE:
            user = User.objects.filter(username=item['username']).first()
            if not user:
                user = User(
                    username=item['username'],
                    email=item['email'],
                    first_name=item['first_name'],
                    last_name=item['last_name'],
                    is_superuser=item['is_superuser'],
                    is_staff=item['is_staff'],
                    is_active=True,
                )
                user.set_password(item['password'])
                user.save()
                creados += 1
            elif reset_passwords:
                user.email = item['email']
                user.is_active = True
                user.is_superuser = item['is_superuser']
                user.is_staff = item['is_staff']
                user.set_password(item['password'])
                user.save()
                actualizados += 1

            personal = Personal.objects.filter(user=user).first() or Personal.objects.filter(email=item['email']).first()
            if not personal:
                Personal.objects.create(
                    user=user,
                    nombre=item['first_name'],
                    apellido=item['last_name'],
                    email=item['email'],
                    telefono=item['telefono'],
                    cargo=item['cargo'],
                    rol=item['rol'],
                    activo=True,
                    fecha_ingreso=today - timedelta(days=item['dias_antiguedad']),
                )
            elif reset_passwords:
                personal.user = user
                personal.activo = True
                personal.rol = item['rol']
                personal.save(update_fields=['user', 'activo', 'rol'])

        self.stdout.write(
            self.style.SUCCESS(
                f'Cuentas base verificadas sin pérdida de datos (creadas: {creados}, actualizadas: {actualizados}).'
            )
        )
