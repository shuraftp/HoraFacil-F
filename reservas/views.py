"""Vistas públicas y del cliente."""
from datetime import date, timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from usuarios.decorators import rol_requerido
from usuarios.models import Usuario

from .disponibilidad import (
    DIAS_MAXIMOS_RESERVA,
    HoraNoDisponible,
    ahora_local,
    crear_cita,
    horas_disponibles,
    motivo_sin_horas,
)
from .forms import CitaForm
from .models import Barbero, Cita, Servicio


def home(request):
    return render(
        request,
        "reservas/home.html",
        {
            "servicios": Servicio.objects.filter(activo=True)[:6],
            "barberos": Barbero.objects.activos().select_related("usuario")[:4],
        },
    )


@login_required
def servicios(request):
    lista = Servicio.objects.filter(activo=True).prefetch_related("barberos__usuario")
    return render(request, "reservas/servicios.html", {"servicios": lista})


@login_required
def barberos(request):
    lista = (
        Barbero.objects.activos()
        .select_related("usuario")
        .prefetch_related("servicios", "horarios")
    )
    return render(request, "reservas/barberos.html", {"barberos": lista})


@rol_requerido(Usuario.Rol.CLIENTE)
def agendar(request):
    if request.method == "POST":
        form = CitaForm(request.POST)
        if form.is_valid():
            try:
                cita = crear_cita(cliente=request.user, **form.cleaned_data)
            except HoraNoDisponible as e:
                messages.error(request, str(e))
            else:
                messages.success(
                    request,
                    f"¡Listo! Tu hora con {cita.barbero.nombre} quedó agendada para el "
                    f"{cita.fecha:%d-%m-%Y} a las {cita.hora_inicio:%H:%M}.",
                )
                return redirect("reservas:mis_citas")
    else:
        form = CitaForm(
            initial={"servicio": request.GET.get("servicio"), "barbero": request.GET.get("barbero")}
        )

    hoy = ahora_local().date()
    return render(
        request,
        "reservas/agendar.html",
        {
            "form": form,
            "servicios": Servicio.objects.filter(activo=True),
            "barberos": Barbero.objects.activos().select_related("usuario").prefetch_related("servicios"),
            "fecha_min": hoy,
            "fecha_max": hoy + timedelta(days=DIAS_MAXIMOS_RESERVA),
        },
    )


@login_required
def api_disponibilidad(request):
    """Devuelve en JSON las horas disponibles para barbero + servicio + fecha."""
    try:
        barbero = Barbero.objects.activos().get(pk=int(request.GET["barbero"]))
        servicio = Servicio.objects.get(pk=int(request.GET["servicio"]), activo=True)
        fecha = date.fromisoformat(request.GET["fecha"])
    except (KeyError, ValueError, Barbero.DoesNotExist, Servicio.DoesNotExist):
        return JsonResponse({"horas": [], "mensaje": "Datos inválidos."}, status=400)

    if not barbero.servicios.filter(pk=servicio.pk).exists():
        return JsonResponse({"horas": [], "mensaje": f"{barbero.nombre} no realiza este servicio."})

    horas = horas_disponibles(barbero, servicio, fecha)
    return JsonResponse(
        {
            "horas": [h.strftime("%H:%M") for h in horas],
            "mensaje": "" if horas else motivo_sin_horas(barbero, fecha),
        }
    )


@rol_requerido(Usuario.Rol.CLIENTE)
def mis_citas(request):
    hoy = ahora_local().date()
    citas = request.user.citas.select_related("barbero__usuario", "servicio")
    activas = [Cita.Estado.PENDIENTE, Cita.Estado.CONFIRMADA]
    proximas = citas.filter(fecha__gte=hoy, estado__in=activas).order_by("fecha", "hora_inicio")
    historial = citas.exclude(pk__in=proximas.values("pk")).order_by("-fecha", "-hora_inicio")[:30]
    return render(request, "reservas/mis_citas.html", {"proximas": proximas, "historial": historial})


@require_POST
@rol_requerido(Usuario.Rol.CLIENTE)
def cancelar_cita(request, pk):
    cita = get_object_or_404(Cita, pk=pk, cliente=request.user)
    if cita.puede_cancelar:
        cita.estado = Cita.Estado.CANCELADA
        cita.save(update_fields=["estado", "actualizada"])
        messages.success(request, "Tu cita fue cancelada.")
    else:
        messages.error(request, "Esta cita ya no se puede cancelar.")
    return redirect("reservas:mis_citas")
