"""Cálculo de horas disponibles y creación segura de citas."""
from datetime import datetime, timedelta

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from .models import Barbero, Cita

INTERVALO_MINUTOS = 30  # cada cuánto se ofrece una hora de inicio
DIAS_MAXIMOS_RESERVA = 60  # cuánto hacia el futuro se puede agendar


class HoraNoDisponible(Exception):
    pass


def ahora_local():
    return timezone.localtime().replace(tzinfo=None)


def horas_disponibles(barbero, servicio, fecha):
    """Devuelve la lista de horas (time) en que el barbero puede atender el servicio ese día."""
    hoy = ahora_local().date()
    if fecha < hoy or fecha > hoy + timedelta(days=DIAS_MAXIMOS_RESERVA):
        return []
    if barbero.dias_libres.filter(fecha=fecha).exists():
        return []
    horario = barbero.horarios.filter(dia_semana=fecha.weekday(), activo=True).first()
    if not horario:
        return []

    duracion = timedelta(minutes=servicio.duracion_minutos)
    ocupados = [
        (datetime.combine(fecha, inicio), datetime.combine(fecha, fin))
        for inicio, fin in barbero.citas.filter(fecha=fecha)
        .exclude(estado=Cita.Estado.CANCELADA)
        .values_list("hora_inicio", "hora_fin")
    ]

    actual = datetime.combine(fecha, horario.hora_inicio)
    cierre = datetime.combine(fecha, horario.hora_fin)
    ahora = ahora_local()
    horas = []
    while actual + duracion <= cierre:
        fin = actual + duracion
        libre = not any(actual < o_fin and fin > o_inicio for o_inicio, o_fin in ocupados)
        if actual > ahora and libre:
            horas.append(actual.time())
        actual += timedelta(minutes=INTERVALO_MINUTOS)
    return horas


def motivo_sin_horas(barbero, fecha):
    """Mensaje amigable que explica por qué no hay horas ese día."""
    hoy = ahora_local().date()
    if fecha < hoy:
        return "No puedes agendar en una fecha pasada."
    if fecha > hoy + timedelta(days=DIAS_MAXIMOS_RESERVA):
        return f"Solo se puede agendar con hasta {DIAS_MAXIMOS_RESERVA} días de anticipación."
    dia_libre = barbero.dias_libres.filter(fecha=fecha).first()
    if dia_libre:
        return f"{barbero.nombre} no atiende ese día{': ' + dia_libre.motivo if dia_libre.motivo else '.'}"
    if not barbero.horarios.filter(dia_semana=fecha.weekday(), activo=True).exists():
        return f"{barbero.nombre} no trabaja ese día de la semana."
    return "No quedan horas disponibles para ese día. Prueba con otra fecha."


@transaction.atomic
def crear_cita(cliente, barbero, servicio, fecha, hora, notas="", acepta_condiciones=False):
    from .sanciones import reasignar_recargos  # import local: sanciones importa models

    # Bloquea la fila del barbero para evitar que dos clientes tomen la misma hora a la vez.
    barbero = Barbero.objects.select_for_update().get(pk=barbero.pk)
    # Bloquea la fila del cliente: dos reservas simultáneas no pueden saltarse la sanción.
    get_user_model().objects.select_for_update().get(pk=cliente.pk)
    if hora not in horas_disponibles(barbero, servicio, fecha):
        raise HoraNoDisponible("La hora seleccionada ya no está disponible. Elige otra, por favor.")
    inicio = datetime.combine(fecha, hora)
    fin = inicio + timedelta(minutes=servicio.duracion_minutos)
    cita = Cita.objects.create(
        cliente=cliente,
        barbero=barbero,
        servicio=servicio,
        fecha=fecha,
        hora_inicio=hora,
        hora_fin=fin.time(),
        notas=notas,
        acepto_condiciones=acepta_condiciones,
    )
    # El recargo va a la cita más temprana del calendario: puede quedar en esta o en otra
    reasignar_recargos(cliente)
    cita.refresh_from_db()
    return cita


@transaction.atomic
def cancelar_por_cliente(cita, motivo=""):
    """Cancela la cita del cliente. Devuelve True si la cancelación cuenta como falta."""
    from .sanciones import es_cancelacion_tardia, reasignar_recargos

    cita = Cita.objects.select_for_update().get(pk=cita.pk)
    if not cita.puede_cancelar:
        raise ValueError("Esta cita ya no se puede cancelar.")
    cita.estado = Cita.Estado.CANCELADA
    cita.motivo_cancelacion = motivo.strip()[:300]
    cita.cancelada_en = timezone.now()
    cita.cancelada_por = Cita.CanceladaPor.CLIENTE
    cita.cuenta_como_falta = es_cancelacion_tardia(cita, ahora_local())
    cita.save(
        update_fields=[
            "estado", "motivo_cancelacion", "cancelada_en", "cancelada_por",
            "cuenta_como_falta", "actualizada",
        ]
    )
    reasignar_recargos(cita.cliente)  # el recargo de esta cita (si tenía) pasa a la siguiente
    return cita.cuenta_como_falta
