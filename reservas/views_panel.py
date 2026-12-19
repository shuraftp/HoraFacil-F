"""Panel del administrador / jefe de la barbería."""
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from usuarios.decorators import rol_requerido
from usuarios.models import Usuario

from .disponibilidad import ahora_local
from .forms import BarberoForm, DiaLibreForm, FiltroCitasForm, HorarioSemanalForm, ServicioForm
from .models import Barbero, Cita, DiaLibre, Servicio

solo_admin = rol_requerido(Usuario.Rol.ADMIN)


@solo_admin
def panel(request):
    hoy = ahora_local().date()
    citas_hoy = (
        Cita.objects.filter(fecha=hoy)
        .select_related("cliente", "barbero__usuario", "servicio")
        .order_by("hora_inicio")
    )
    stats = {
        "citas_hoy": citas_hoy.exclude(estado=Cita.Estado.CANCELADA).count(),
        "pendientes": Cita.objects.filter(fecha__gte=hoy, estado=Cita.Estado.PENDIENTE).count(),
        "barberos": Barbero.objects.activos().count(),
        "servicios": Servicio.objects.filter(activo=True).count(),
        "ingresos_mes": sum(
            v or 0
            for v in Cita.objects.filter(
                estado=Cita.Estado.COMPLETADA, fecha__year=hoy.year, fecha__month=hoy.month
            ).aggregate(p=Sum("servicio__precio"), r=Sum("recargo")).values()
        ),
        "clientes": Usuario.objects.filter(rol=Usuario.Rol.CLIENTE).count(),
    }
    return render(
        request,
        "panel/dashboard.html",
        {"seccion": "panel", "stats": stats, "citas_hoy": citas_hoy, "hoy": hoy},
    )


# ---------- Barberos ----------

@solo_admin
def barberos_lista(request):
    hoy = ahora_local().date()
    barberos = (
        Barbero.objects.select_related("usuario")
        .prefetch_related("servicios", "horarios")
        .con_calificaciones()
        .annotate(
            proximas=Count(
                "citas",
                filter=Q(citas__fecha__gte=hoy)
                & Q(citas__estado__in=[Cita.Estado.PENDIENTE, Cita.Estado.CONFIRMADA]),
            )
        )
    )
    return render(request, "panel/barberos.html", {"seccion": "barberos", "barberos": barberos})


@solo_admin
def barbero_crear(request):
    form = BarberoForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        barbero = form.save()
        messages.success(request, f"Barbero {barbero.nombre} creado. Ahora define su horario.")
        return redirect("reservas:panel_horario", pk=barbero.pk)
    return render(
        request, "panel/barbero_form.html", {"seccion": "barberos", "form": form, "titulo": "Nuevo barbero"}
    )


@solo_admin
def barbero_editar(request, pk):
    barbero = get_object_or_404(Barbero.objects.select_related("usuario"), pk=pk)
    form = BarberoForm(request.POST or None, barbero=barbero)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Datos del barbero actualizados.")
        return redirect("reservas:panel_barberos")
    return render(
        request,
        "panel/barbero_form.html",
        {"seccion": "barberos", "form": form, "barbero": barbero, "titulo": f"Editar a {barbero.nombre}"},
    )


@require_POST
@solo_admin
def barbero_toggle(request, pk):
    barbero = get_object_or_404(Barbero, pk=pk)
    barbero.activo = not barbero.activo
    barbero.save(update_fields=["activo"])
    estado = "activado" if barbero.activo else "desactivado"
    messages.success(request, f"{barbero.nombre} fue {estado}.")
    return redirect("reservas:panel_barberos")


@solo_admin
def barbero_horario(request, pk):
    barbero = get_object_or_404(Barbero.objects.select_related("usuario"), pk=pk)
    accion = request.POST.get("accion") if request.method == "POST" else None

    form_horario = HorarioSemanalForm(
        request.POST if accion == "horario" else None, barbero=barbero
    )
    form_libre = DiaLibreForm(request.POST if accion == "dia_libre" else None, barbero=barbero)

    if accion == "horario" and form_horario.is_valid():
        form_horario.save()
        messages.success(request, f"Horario de {barbero.nombre} guardado.")
        return redirect("reservas:panel_horario", pk=pk)
    if accion == "dia_libre" and form_libre.is_valid():
        form_libre.save()
        messages.success(request, "Día libre agregado.")
        return redirect("reservas:panel_horario", pk=pk)

    hoy = ahora_local().date()
    return render(
        request,
        "panel/horario.html",
        {
            "seccion": "barberos",
            "barbero": barbero,
            "form_horario": form_horario,
            "form_libre": form_libre,
            "dias_libres": barbero.dias_libres.filter(fecha__gte=hoy),
        },
    )


@require_POST
@solo_admin
def dia_libre_eliminar(request, pk, dia_pk):
    get_object_or_404(DiaLibre, pk=dia_pk, barbero_id=pk).delete()
    messages.success(request, "Día libre eliminado.")
    return redirect("reservas:panel_horario", pk=pk)


# ---------- Servicios ----------

@solo_admin
def servicios_lista(request):
    servicios = Servicio.objects.annotate(n_barberos=Count("barberos")).order_by("-activo", "nombre")
    return render(request, "panel/servicios.html", {"seccion": "servicios", "servicios": servicios})


@solo_admin
def servicio_form(request, pk=None):
    servicio = get_object_or_404(Servicio, pk=pk) if pk else None
    form = ServicioForm(request.POST or None, instance=servicio)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Servicio guardado.")
        return redirect("reservas:panel_servicios")
    titulo = f"Editar «{servicio}»" if servicio else "Nuevo servicio"
    return render(request, "panel/servicio_form.html", {"seccion": "servicios", "form": form, "titulo": titulo})


# ---------- Citas ----------

@solo_admin
def citas_lista(request):
    filtro = FiltroCitasForm(request.GET or None)
    citas = Cita.objects.select_related("cliente", "barbero__usuario", "servicio").order_by(
        "-fecha", "-hora_inicio"
    )
    if filtro.is_valid():
        d = filtro.cleaned_data
        if d.get("fecha"):
            citas = citas.filter(fecha=d["fecha"])
        if d.get("barbero"):
            citas = citas.filter(barbero=d["barbero"])
        if d.get("estado"):
            citas = citas.filter(estado=d["estado"])
    pagina = Paginator(citas, 20).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)
    return render(
        request,
        "panel/citas.html",
        {"seccion": "citas", "filtro": filtro, "pagina": pagina, "params": params.urlencode()},
    )
