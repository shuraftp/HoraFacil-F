from datetime import time, timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .disponibilidad import HoraNoDisponible, ahora_local, crear_cita, horas_disponibles
from .models import Barbero, Cita, DiaLibre, HorarioBarbero, Servicio

Usuario = get_user_model()


class BaseDatos(TestCase):
    def setUp(self):
        self.servicio = Servicio.objects.create(nombre="Corte", duracion_minutos=60, precio=10000)
        ub = Usuario.objects.create_user("barbero", "b@x.cl", "clave-segura-123", rol=Usuario.Rol.BARBERO)
        self.barbero = Barbero.objects.create(usuario=ub)
        self.barbero.servicios.add(self.servicio)
        self.manana = ahora_local().date() + timedelta(days=1)
        HorarioBarbero.objects.create(
            barbero=self.barbero, dia_semana=self.manana.weekday(),
            hora_inicio=time(10, 0), hora_fin=time(13, 0),
        )
        self.cliente = Usuario.objects.create_user("cliente", "c@x.cl", "clave-segura-123")
        self.admin = Usuario.objects.create_user("jefe", "j@x.cl", "clave-segura-123", rol=Usuario.Rol.ADMIN)


class DisponibilidadTests(BaseDatos):
    def test_horas_dentro_del_horario(self):
        horas = horas_disponibles(self.barbero, self.servicio, self.manana)
        self.assertEqual(horas, [time(10, 0), time(10, 30), time(11, 0), time(11, 30), time(12, 0)])

    def test_cita_bloquea_horas_que_se_solapan(self):
        crear_cita(self.cliente, self.barbero, self.servicio, self.manana, time(11, 0))
        horas = horas_disponibles(self.barbero, self.servicio, self.manana)
        self.assertEqual(horas, [time(10, 0), time(12, 0)])

    def test_cita_cancelada_libera_hora(self):
        cita = crear_cita(self.cliente, self.barbero, self.servicio, self.manana, time(11, 0))
        cita.estado = Cita.Estado.CANCELADA
        cita.save()
        self.assertIn(time(11, 0), horas_disponibles(self.barbero, self.servicio, self.manana))

    def test_no_permite_doble_reserva(self):
        crear_cita(self.cliente, self.barbero, self.servicio, self.manana, time(10, 0))
        with self.assertRaises(HoraNoDisponible):
            crear_cita(self.cliente, self.barbero, self.servicio, self.manana, time(10, 30))

    def test_dia_libre_sin_horas(self):
        DiaLibre.objects.create(barbero=self.barbero, fecha=self.manana)
        self.assertEqual(horas_disponibles(self.barbero, self.servicio, self.manana), [])


class AccesoPorRolTests(BaseDatos):
    def test_cliente_agenda_por_la_web(self):
        self.client.force_login(self.cliente)
        r = self.client.post(reverse("reservas:agendar"), {
            "servicio": self.servicio.pk, "barbero": self.barbero.pk,
            "fecha": self.manana.isoformat(), "hora": "10:00",
        })
        self.assertRedirects(r, reverse("reservas:mis_citas"))
        self.assertEqual(Cita.objects.count(), 1)

    def test_api_disponibilidad(self):
        self.client.force_login(self.cliente)
        r = self.client.get(reverse("reservas:api_disponibilidad"), {
            "servicio": self.servicio.pk, "barbero": self.barbero.pk, "fecha": self.manana.isoformat(),
        })
        self.assertEqual(r.json()["horas"][0], "10:00")

    def test_cliente_no_entra_al_panel(self):
        self.client.force_login(self.cliente)
        r = self.client.get(reverse("reservas:panel"))
        self.assertRedirects(r, reverse("usuarios:inicio"), fetch_redirect_response=False)

    def test_barbero_ve_su_agenda_y_detalle(self):
        cita = crear_cita(self.cliente, self.barbero, self.servicio, self.manana, time(10, 0))
        self.client.force_login(self.barbero.usuario)
        r = self.client.get(reverse("reservas:agenda_barbero"), {"fecha": self.manana.isoformat()})
        self.assertContains(r, "Corte")
        r = self.client.get(reverse("reservas:cita_detalle", args=[cita.pk]))
        self.assertContains(r, self.cliente.email)

    def test_barbero_confirma_cita(self):
        cita = crear_cita(self.cliente, self.barbero, self.servicio, self.manana, time(10, 0))
        self.client.force_login(self.barbero.usuario)
        self.client.post(reverse("reservas:cambiar_estado", args=[cita.pk]), {"estado": "CONFIRMADA"})
        cita.refresh_from_db()
        self.assertEqual(cita.estado, Cita.Estado.CONFIRMADA)

    def test_admin_crea_barbero_y_horario(self):
        self.client.force_login(self.admin)
        r = self.client.post(reverse("reservas:panel_barbero_crear"), {
            "first_name": "Pedro", "last_name": "Lagos", "username": "pedro",
            "email": "pedro@x.cl", "password": "Clave-Muy-Segura-9", "servicios": [self.servicio.pk],
            "activo": "on",
        })
        nuevo = Barbero.objects.get(usuario__username="pedro")
        self.assertRedirects(r, reverse("reservas:panel_horario", args=[nuevo.pk]))
        self.assertEqual(nuevo.usuario.rol, Usuario.Rol.BARBERO)

        datos = {"accion": "horario", "trabaja_0": "on", "inicio_0": "09:00", "fin_0": "18:00"}
        self.client.post(reverse("reservas:panel_horario", args=[nuevo.pk]), datos)
        self.assertTrue(nuevo.horarios.filter(dia_semana=0, activo=True).exists())

    def test_paginas_cargan(self):
        crear_cita(self.cliente, self.barbero, self.servicio, self.manana, time(10, 0))
        self.client.force_login(self.admin)
        for nombre in ["panel", "panel_barberos", "panel_servicios", "panel_citas", "panel_servicio_crear"]:
            self.assertEqual(self.client.get(reverse(f"reservas:{nombre}")).status_code, 200, nombre)
        self.client.force_login(self.cliente)
        for nombre in ["servicios", "barberos", "agendar", "mis_citas"]:
            self.assertEqual(self.client.get(reverse(f"reservas:{nombre}")).status_code, 200, nombre)
        self.client.logout()
        self.assertEqual(self.client.get(reverse("reservas:home")).status_code, 200)
        self.assertEqual(self.client.get(reverse("usuarios:registro")).status_code, 200)
