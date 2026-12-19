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
            "fecha": self.manana.isoformat(), "hora": "10:00", "acepta_condiciones": "on",
        })
        self.assertRedirects(r, reverse("reservas:mis_citas"))
        self.assertEqual(Cita.objects.count(), 1)
        self.assertTrue(Cita.objects.get().acepto_condiciones)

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


class CalificacionTests(BaseDatos):
    def url(self):
        return reverse("reservas:calificar_barbero", args=[self.barbero.pk])

    def test_cliente_califica_y_cambia_su_nota(self):
        from .models import Calificacion

        self.client.force_login(self.cliente)
        self.client.post(self.url(), {"puntaje": 7})  # 3.5 estrellas
        resp = self.client.post(self.url(), {"puntaje": 9}, HTTP_ACCEPT="application/json")
        self.assertEqual(resp.json()["promedio"], 4.5)
        self.assertEqual(Calificacion.objects.filter(barbero=self.barbero, cliente=self.cliente).count(), 1)
        self.assertEqual(Calificacion.objects.get().puntaje, 9)

    def test_quitar_y_puntaje_invalido(self):
        from .models import Calificacion

        self.client.force_login(self.cliente)
        self.client.post(self.url(), {"puntaje": 4})
        self.client.post(self.url(), {"puntaje": 0})
        self.assertFalse(Calificacion.objects.exists())
        resp = self.client.post(self.url(), {"puntaje": 11}, HTTP_ACCEPT="application/json")
        self.assertEqual(resp.status_code, 400)

    def test_solo_clientes_califican(self):
        from .models import Calificacion

        self.client.force_login(self.barbero.usuario)
        self.client.post(self.url(), {"puntaje": 10})
        self.assertFalse(Calificacion.objects.exists())

    def test_promedio_en_pagina_de_barberos(self):
        from .models import Calificacion

        otro = Usuario.objects.create_user("otro", "o@x.cl", "clave-segura-123")
        Calificacion.objects.create(barbero=self.barbero, cliente=self.cliente, puntaje=10)
        Calificacion.objects.create(barbero=self.barbero, cliente=otro, puntaje=7)
        self.client.force_login(self.cliente)
        resp = self.client.get(reverse("reservas:barberos"))
        self.assertContains(resp, "2 calificaciones")
        self.assertEqual(resp.context["barberos"][0].promedio, 4.25)
        self.assertEqual(resp.context["barberos"][0].mi_puntaje, 10)


class PromedioEnOtrasVistasTests(BaseDatos):
    def setUp(self):
        super().setUp()
        from .models import Calificacion

        otro = Usuario.objects.create_user("otro", "o@x.cl", "clave-segura-123")
        Calificacion.objects.create(barbero=self.barbero, cliente=self.cliente, puntaje=9)
        Calificacion.objects.create(barbero=self.barbero, cliente=otro, puntaje=8)
        # 2 citas futuras: el conteo de citas no debe mezclarse con el de calificaciones
        crear_cita(self.cliente, self.barbero, self.servicio, self.manana, time(10, 0))
        crear_cita(otro, self.barbero, self.servicio, self.manana, time(11, 0))

    def test_panel_barberos(self):
        self.client.force_login(self.admin)
        b = self.client.get(reverse("reservas:panel_barberos")).context["barberos"][0]
        self.assertEqual((b.promedio, b.total_calificaciones, b.proximas), (4.25, 2, 2))

    def test_inicio_muestra_solo_si_hay_calificaciones(self):
        b = self.client.get(reverse("reservas:home")).context["barberos"][0]
        self.assertEqual(b.promedio, 4.25)
        from .models import Calificacion

        Calificacion.objects.all().delete()
        resp = self.client.get(reverse("reservas:home"))
        self.assertEqual(resp.context["barberos"][0].total_calificaciones, 0)
        self.assertNotContains(resp, "hf-stars")

    def test_agenda_barbero(self):
        self.client.force_login(self.barbero.usuario)
        resp = self.client.get(reverse("reservas:agenda_barbero"))
        self.assertEqual(resp.context["calificacion"], {"promedio": 4.25, "total": 2})
        self.assertContains(resp, "2 calificaciones")


class SancionesTests(BaseDatos):
    """Cancelación con motivo, faltas, recargo de $3.000 y sus vías de escape."""

    def cita(self, dias, estado=Cita.Estado.PENDIENTE, hora=time(10, 0), **extra):
        fecha = ahora_local().date() + timedelta(days=dias)
        return Cita.objects.create(
            cliente=self.cliente, barbero=self.barbero, servicio=self.servicio, fecha=fecha,
            hora_inicio=hora, hora_fin=time(hora.hour + 1, 0), estado=estado, **extra,
        )

    def faltas(self, n):
        for i in range(n):
            self.cita(-10 - i, estado=Cita.Estado.CANCELADA, cuenta_como_falta=True)

    def agendar(self, hora="10:00"):
        return crear_cita(self.cliente, self.barbero, self.servicio, self.manana, time.fromisoformat(hora))

    def cancelar(self, cita, motivo=""):
        self.client.force_login(self.cliente)
        return self.client.post(reverse("reservas:cancelar_cita", args=[cita.pk]), {"motivo": motivo})

    def test_cancelar_con_anticipacion_guarda_motivo_y_no_es_falta(self):
        c = self.cita(5)
        self.cancelar(c, "Viaje de trabajo")
        c.refresh_from_db()
        self.assertEqual(c.estado, Cita.Estado.CANCELADA)
        self.assertEqual(c.motivo_cancelacion, "Viaje de trabajo")
        self.assertEqual(c.cancelada_por, Cita.CanceladaPor.CLIENTE)
        self.assertFalse(c.cuenta_como_falta)

    def test_cancelar_el_dia_anterior_es_falta(self):
        c = self.cita(1)
        self.cancelar(c)  # sin motivo: es opcional
        c.refresh_from_db()
        self.assertTrue(c.cuenta_como_falta)

    def test_tres_faltas_generan_un_recargo(self):
        self.faltas(2)
        self.assertEqual(self.agendar("10:00").recargo, 0)
        Cita.objects.all().filter(estado=Cita.Estado.PENDIENTE).delete()
        self.faltas(1)
        con_recargo = self.agendar("11:00")
        self.assertEqual(con_recargo.recargo, 3000)
        self.assertEqual(con_recargo.total, 10000 + 3000)
        # Una cita posterior no paga de nuevo
        self.assertEqual(self.agendar("12:00").recargo, 0)

    def test_agendar_antes_traslada_el_recargo(self):
        """El truco: agendar 22:00 (con recargo) y luego 21:00. El recargo debe pasar a la de las 21:00."""
        self.faltas(3)
        tarde = self.agendar("12:00")
        self.assertEqual(tarde.recargo, 3000)
        temprano = self.agendar("10:00")
        tarde.refresh_from_db()
        self.assertEqual((temprano.recargo, tarde.recargo), (3000, 0))
        # Y si cancela la temprana, vuelve a la de las 12:00
        self.cancelar(temprano)
        tarde.refresh_from_db()
        self.assertEqual(tarde.recargo, 3000)

    def test_recargos_se_suman(self):
        self.faltas(7)  # 2 recargos completos + 1 falta
        self.assertEqual(self.agendar().recargo, 6000)

    def test_nueva_falta_se_suma_a_una_cita_ya_agendada(self):
        self.faltas(5)
        agendada = self.agendar("10:00")
        self.assertEqual(agendada.recargo, 3000)
        otra = self.cita(1, hora=time(12, 0))
        self.cancelar(otra)  # cancelación tardía: 6.ª falta
        agendada.refresh_from_db()
        self.assertEqual(agendada.recargo, 6000)

    def test_cancelar_la_cita_con_recargo_no_borra_la_sancion(self):
        self.faltas(3)
        con_recargo = self.agendar()
        self.assertEqual(con_recargo.recargo, 3000)
        Cita.objects.filter(pk=con_recargo.pk).update(fecha=ahora_local().date() + timedelta(days=5))
        self.cancelar(con_recargo)  # con anticipación: no suma falta, pero la deuda sigue
        con_recargo.refresh_from_db()
        self.assertEqual(con_recargo.recargo, 0)
        self.assertEqual(self.agendar().recargo, 3000)

    def test_no_asistir_a_la_cita_con_recargo_no_borra_la_sancion(self):
        self.faltas(3)
        pasada = self.cita(-1, estado=Cita.Estado.CONFIRMADA, recargo=3000)
        self.client.force_login(self.barbero.usuario)
        self.client.post(reverse("reservas:cambiar_estado", args=[pasada.pk]), {"estado": "NO_ASISTIO"})
        pasada.refresh_from_db()
        self.assertEqual(pasada.recargo, 0)
        self.assertEqual(self.agendar().recargo, 3000)  # 4 faltas: sigue debiendo 1 recargo

    def test_completar_la_cita_con_recargo_salda_la_sancion(self):
        self.faltas(3)
        self.cita(-1, estado=Cita.Estado.COMPLETADA, recargo=3000)
        primera = self.agendar("10:00")
        self.assertEqual(primera.recargo, 0)
        self.faltas(3)  # 6 faltas, 1 recargo pagado: debe 3.000
        segunda = self.agendar("11:00")
        primera.refresh_from_db()
        # La deuda va a la cita más temprana (10:00), no a la recién agendada
        self.assertEqual((primera.recargo, segunda.recargo), (3000, 0))

    def test_no_se_presento_solo_despues_de_la_hora_y_cuenta_como_falta(self):
        self.client.force_login(self.barbero.usuario)
        url = lambda c: reverse("reservas:cambiar_estado", args=[c.pk])  # noqa: E731
        futura = self.cita(1)
        self.client.post(url(futura), {"estado": "NO_ASISTIO"})
        futura.refresh_from_db()
        self.assertEqual(futura.estado, Cita.Estado.PENDIENTE)

        pasada = self.cita(-1, estado=Cita.Estado.CONFIRMADA)
        self.client.post(url(pasada), {"estado": "NO_ASISTIO"})
        pasada.refresh_from_db()
        self.assertEqual((pasada.estado, pasada.cuenta_como_falta), (Cita.Estado.NO_ASISTIO, True))

        self.client.post(url(pasada), {"estado": "COMPLETADA"})  # corrección: sí asistió
        pasada.refresh_from_db()
        self.assertEqual((pasada.estado, pasada.cuenta_como_falta), (Cita.Estado.COMPLETADA, False))

    def test_cancelacion_del_barbero_no_es_falta(self):
        c = self.cita(1)
        self.client.force_login(self.barbero.usuario)
        self.client.post(reverse("reservas:cambiar_estado", args=[c.pk]), {"estado": "CANCELADA"})
        c.refresh_from_db()
        self.assertEqual((c.estado, c.cancelada_por, c.cuenta_como_falta),
                         (Cita.Estado.CANCELADA, Cita.CanceladaPor.BARBERO, False))

    def test_agendar_exige_aceptar_condiciones(self):
        self.client.force_login(self.cliente)
        self.client.post(reverse("reservas:agendar"), {
            "servicio": self.servicio.pk, "barbero": self.barbero.pk,
            "fecha": self.manana.isoformat(), "hora": "10:00",
        })
        self.assertFalse(Cita.objects.exists())

    def test_paginas_muestran_la_sancion(self):
        self.faltas(3)
        self.cita(3)
        self.client.force_login(self.cliente)
        for nombre in ["agendar", "mis_citas"]:
            self.assertContains(self.client.get(reverse(f"reservas:{nombre}")), "recargo pendiente")
