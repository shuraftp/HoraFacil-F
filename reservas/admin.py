from django.contrib import admin

from .models import Barbero, Calificacion, Cita, DiaLibre, HorarioBarbero, Servicio


@admin.register(Servicio)
class ServicioAdmin(admin.ModelAdmin):
    list_display = ("nombre", "duracion_minutos", "precio", "activo")
    list_filter = ("activo",)
    search_fields = ("nombre",)


class HorarioInline(admin.TabularInline):
    model = HorarioBarbero
    extra = 0


class DiaLibreInline(admin.TabularInline):
    model = DiaLibre
    extra = 0


@admin.register(Barbero)
class BarberoAdmin(admin.ModelAdmin):
    list_display = ("nombre", "especialidad", "activo")
    list_filter = ("activo",)
    filter_horizontal = ("servicios",)
    inlines = [HorarioInline, DiaLibreInline]


@admin.register(Cita)
class CitaAdmin(admin.ModelAdmin):
    list_display = ("fecha", "hora_inicio", "cliente", "barbero", "servicio", "estado")
    list_filter = ("estado", "barbero", "fecha")
    search_fields = ("cliente__username", "cliente__first_name", "cliente__last_name")
    date_hierarchy = "fecha"


@admin.register(Calificacion)
class CalificacionAdmin(admin.ModelAdmin):
    list_display = ("barbero", "cliente", "estrellas", "actualizada")
    list_filter = ("barbero",)
    search_fields = ("cliente__username", "cliente__first_name", "cliente__last_name")
