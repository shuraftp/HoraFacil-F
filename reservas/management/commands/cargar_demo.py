"""Carga datos de demostración: administrador, barberos, servicios, horarios y un cliente.

Uso:  python manage.py cargar_demo
"""
from datetime import time

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction

from reservas.models import Barbero, HorarioBarbero, Servicio

Usuario = get_user_model()

SERVICIOS = [
    ("Corte clásico", "Corte con tijera y máquina, lavado y peinado.", 30, 10000),
    ("Corte + barba", "Corte completo más perfilado y arreglo de barba con navaja.", 60, 16000),
    ("Arreglo de barba", "Perfilado, rebaje y toalla caliente.", 30, 7000),
    ("Fade / degradado", "Degradado a máquina con terminaciones a navaja.", 45, 12000),
    ("Corte infantil", "Corte para niños hasta 12 años.", 30, 8000),
    ("Afeitado tradicional", "Afeitado con navaja, toallas calientes y bálsamo.", 30, 9000),
]

BARBEROS = [
    ("carlos", "Carlos", "Muñoz", "Fade y degradados", "10 años de experiencia en cortes modernos."),
    ("diego", "Diego", "Rojas", "Barba y afeitado clásico", "Especialista en barbería tradicional."),
    ("matias", "Matías", "Soto", "Cortes clásicos e infantiles", "Paciencia infinita con los más pequeños."),
]

PASSWORD_DEMO = "HoraFacil2026"


class Command(BaseCommand):
    help = "Carga datos de demostración en la base de datos."

    @transaction.atomic
    def handle(self, *args, **options):
        servicios = []
        for nombre, desc, dur, precio in SERVICIOS:
            s, _ = Servicio.objects.get_or_create(
                nombre=nombre, defaults={"descripcion": desc, "duracion_minutos": dur, "precio": precio}
            )
            servicios.append(s)

        self._usuario("jefe", "Ana", "Pérez", Usuario.Rol.ADMIN, staff=True)
        self._usuario("cliente", "Juan", "González", Usuario.Rol.CLIENTE)

        for i, (username, nombre, apellido, esp, bio) in enumerate(BARBEROS):
            u = self._usuario(username, nombre, apellido, Usuario.Rol.BARBERO)
            barbero, _ = Barbero.objects.get_or_create(
                usuario=u, defaults={"especialidad": esp, "biografia": bio}
            )
            # Cada barbero hace todos los servicios menos uno (para que se note el filtro)
            barbero.servicios.set([s for j, s in enumerate(servicios) if j % 3 != i])
            for dia in range(6):  # lunes a sábado
                fin = time(15, 0) if dia == 5 else time(19, 0)
                HorarioBarbero.objects.update_or_create(
                    barbero=barbero,
                    dia_semana=dia,
                    defaults={"hora_inicio": time(10, 0), "hora_fin": fin, "activo": True},
                )

        self.stdout.write(self.style.SUCCESS("Datos de demostración cargados."))
        self.stdout.write(f"Contraseña de todas las cuentas demo: {PASSWORD_DEMO}")
        self.stdout.write("  Administrador: jefe | Barberos: carlos, diego, matias | Cliente: cliente")

    def _usuario(self, username, nombre, apellido, rol, staff=False):
        u, creado = Usuario.objects.get_or_create(
            username=username,
            defaults={
                "first_name": nombre,
                "last_name": apellido,
                "email": f"{username}@horafacil.demo",
                "rol": rol,
                "is_staff": staff,
            },
        )
        if creado:
            u.set_password(PASSWORD_DEMO)
            u.save()
        return u
