"""Vistas del barbero: agenda y detalle de citas (el detalle también lo usa el administrador)."""
from datetime import date, timedelta

from django.contrib import messages
from django.db.models import Count, Q, Sum
from django.utils import timezone
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from usuarios.decorators import rol_requerido
from usuarios.models import Usuario

from .disponibilidad import ahora_local
from .models import Barbero, Cita
from .sanciones import reasignar_recargos


def _fecha_param(request):
    try:
        return date.fromisoformat(request.GET.get("fecha", ""))
    except ValueError:
        return ahora_local().date()


@rol_requerido(Usuario.Rol.BARBERO)
def agenda_barbero(request):
    barbero = Barbero.objects.filter(usuario=request.user).first()
    if barbero is None:
        messages.error(request, "Tu cuenta aún no tiene un perfil de barbero. Contacta al administrador.")
        return redirect("reservas:home")

    fecha = _fecha_param(request)
    hoy = ahora_local().date()
    citas_dia = (
        barbero.citas.filter(fecha=fecha)
        .select_related("cliente", "servicio")
        .order_by("hora_inicio")
    )
    no_canceladas = citas_dia.exclude(estado=Cita.Estado.CANCELADA)
    atendidas = no_canceladas.exclude(estado=Cita.Estado.NO_ASISTIO)

    # Tira semanal con el número de citas de cada día
    lunes = fecha - timedelta(days=fecha.weekday())
    conteo = dict(
        barbero.citas.filter(fecha__range=(lunes, lunes + timedelta(days=6)))
        .exclude(estado=Cita.Estado.CANCELADA)
        .order_by()
        .values_list("fecha")
        .annotate(n=Count("id"))
    )
    semana = [
        {"fecha": lunes + timedelta(days=i), "total": conteo.get(lunes + timedelta(days=i), 0)}
        for i in range(7)
    ]

    resumen = no_canceladas.aggregate(
        total=Count("id"),
        pendientes=Count("id", filter=Q(estado=Cita.Estado.PENDIENTE)),
        completadas=Count("id", filter=Q(estado=Cita.Estado.COMPLETADA)),
    )
    montos = atendidas.aggregate(p=Sum("servicio__precio"), r=Sum("recargo"))
    resumen["ingresos"] = (montos["p"] or 0) + (montos["r"] or 0)  # sin "no se presentó"

    contexto = {
        "barbero": barbero,
        "fecha": fecha,
        "hoy": hoy,
        "semana": semana,
        "semana_anterior": lunes - timedelta(days=7),
        "semana_siguiente": lunes + timedelta(days=7),
        "citas": citas_dia,
        "horario": barbero.horarios.filter(dia_semana=fecha.weekday(), activo=True).first(),
        "dia_libre": barbero.dias_libres.filter(fecha=fecha).first(),
        "resumen": resumen,
        "calificacion": barbero.resumen_calificaciones(),
        "pendientes_futuras": barbero.citas.filter(
            fecha__gte=hoy, estado=Cita.Estado.PENDIENTE
        ).count(),
    }
    return render(request, "barbero/agenda.html", contexto)


def _obtener_cita(request, pk):
    cita = get_object_or_404(
        Cita.objects.select_related("cliente", "servicio", "barbero__usuario"), pk=pk
    )
    if not request.user.es_admin and cita.barbero.usuario_id != request.user.id:
        raise Http404
    return cita


@rol_requerido(Usuario.Rol.BARBERO, Usuario.Rol.ADMIN)
def cita_detalle(request, pk):
    cita = _obtener_cita(request, pk)
    visitas = (
        Cita.objects.filter(cliente=cita.cliente, estado=Cita.Estado.COMPLETADA)
        .exclude(pk=cita.pk)
        .select_related("servicio", "barbero__usuario")
        .order_by("-fecha")
    )
    return render(
        request,
        "barbero/cita_detalle.html",
        {"cita": cita, "visitas": visitas[:5], "total_visitas": visitas.count()},
    )


@require_POST
@rol_requerido(Usuario.Rol.BARBERO, Usuario.Rol.ADMIN)
def cambiar_estado(request, pk):
    cita = _obtener_cita(request, pk)
    nuevo = request.POST.get("estado")
    if nuevo not in [e for e, _ in cita.estados_siguientes]:
        messages.error(request, "Cambio de estado no permitido.")
        return redirect("reservas:cita_detalle", pk=cita.pk)

    campos = ["estado", "cuenta_como_falta", "actualizada"]
    cita.estado = nuevo
    if nuevo == Cita.Estado.CANCELADA:
        # Cancelación del local: nunca cuenta como falta del cliente
        cita.cancelada_en = timezone.now()
        cita.cancelada_por = Cita.CanceladaPor.ADMIN if request.user.es_admin else Cita.CanceladaPor.BARBERO
        cita.cuenta_como_falta = False
        campos += ["cancelada_en", "cancelada_por"]
    else:
        # NO_ASISTIO suma una falta; COMPLETADA (incluida la corrección de un "no se presentó") la quita
        cita.cuenta_como_falta = nuevo == Cita.Estado.NO_ASISTIO
    cita.save(update_fields=campos)
    reasignar_recargos(cita.cliente)  # recalcula la deuda y la pone en su próxima cita
    messages.success(request, f"La cita quedó «{cita.get_estado_display()}».")
    return redirect("reservas:cita_detalle", pk=cita.pk)
