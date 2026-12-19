"""Reglas de sanción por cancelaciones tardías e inasistencias.

Regla:
- Cuenta como FALTA:
    * que el cliente cancele su cita el día anterior o el mismo día de la cita, o
    * que el barbero/administrador marque la cita como "No se presentó".
  (Las cancelaciones hechas por el barbero o el administrador nunca cuentan.)
- Cada 3 faltas suman $3.000 de recargo. Los recargos se ACUMULAN:
  3 faltas = $3.000, 6 faltas = $6.000, 9 faltas = $9.000...
- Toda la deuda se cobra en la PRÓXIMA CITA DEL CALENDARIO del cliente
  (la activa más temprana por fecha y hora), sin importar en qué orden agendó.

Protección contra trucos:
- Deuda = (faltas // 3) x $3.000 - recargos ya pagados (citas COMPLETADAS).
  Solo una cita completada salda el recargo; cancelar o no asistir no lo borra.
- reasignar_recargos() se ejecuta cada vez que el cliente agenda, cancela o
  cambia el estado de una cita: pone toda la deuda en su cita activa más temprana
  y deja en $0 las demás. Así, agendar una hora ANTES de la cita con recargo
  traslada el recargo a esa hora nueva.
- Se bloquea la fila del cliente mientras se recalcula, para que dos operaciones
  simultáneas no se salten la sanción.
"""
from dataclasses import dataclass
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Sum

from .models import Cita

FALTAS_PARA_SANCION = 3
MONTO_RECARGO = 3000
DIAS_AVISO = 1  # cancelar con menos de este aviso (en días calendario) cuenta como falta

ESTADOS_ACTIVOS = [Cita.Estado.PENDIENTE, Cita.Estado.CONFIRMADA]


def es_cancelacion_tardia(cita, ahora):
    """True si se cancela el día anterior a la cita o el mismo día."""
    return ahora.date() >= cita.fecha - timedelta(days=DIAS_AVISO)


def deuda_pendiente(cliente):
    """Monto de recargo que el cliente aún no ha pagado."""
    citas = Cita.objects.filter(cliente=cliente)
    faltas = citas.filter(cuenta_como_falta=True).count()
    generada = (faltas // FALTAS_PARA_SANCION) * MONTO_RECARGO
    pagada = (
        citas.filter(estado=Cita.Estado.COMPLETADA).aggregate(t=Sum("recargo"))["t"] or 0
    )
    return max(generada - pagada, 0)


def proxima_cita_activa(cliente):
    return (
        Cita.objects.filter(cliente=cliente, estado__in=ESTADOS_ACTIVOS)
        .order_by("fecha", "hora_inicio")
        .first()
    )


@transaction.atomic
def reasignar_recargos(cliente):
    """Pone toda la deuda en la cita activa más temprana del cliente. Devuelve la deuda."""
    get_user_model().objects.select_for_update().get(pk=cliente.pk)
    deuda = deuda_pendiente(cliente)

    # Las citas canceladas o a las que no asistió no cobran recargo (la deuda sigue viva)
    Cita.objects.filter(cliente=cliente, recargo__gt=0).exclude(
        estado__in=ESTADOS_ACTIVOS + [Cita.Estado.COMPLETADA]
    ).update(recargo=0)

    activas = (
        Cita.objects.select_for_update()
        .filter(cliente=cliente, estado__in=ESTADOS_ACTIVOS)
        .order_by("fecha", "hora_inicio")
    )
    for i, cita in enumerate(activas):
        nuevo = deuda if i == 0 else 0
        if cita.recargo != nuevo:
            cita.recargo = nuevo
            cita.save(update_fields=["recargo", "actualizada"])
    return deuda


@dataclass
class EstadoSanciones:
    faltas: int  # total histórico
    deuda: int  # recargo pendiente de pago (se cobra en la próxima cita)
    faltas_en_ciclo: int  # faltas acumuladas hacia el próximo recargo (0, 1 o 2)
    proxima_cita: Cita | None  # cita activa más temprana (la que lleva el recargo)

    @property
    def faltas_restantes(self):
        """Cuántas faltas más suman un nuevo recargo."""
        return FALTAS_PARA_SANCION - self.faltas_en_ciclo


def estado_sanciones(cliente):
    faltas = Cita.objects.filter(cliente=cliente, cuenta_como_falta=True).count()
    return EstadoSanciones(
        faltas=faltas,
        deuda=deuda_pendiente(cliente),
        faltas_en_ciclo=faltas % FALTAS_PARA_SANCION,
        proxima_cita=proxima_cita_activa(cliente),
    )
