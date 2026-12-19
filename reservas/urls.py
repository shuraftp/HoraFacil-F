from django.urls import path

from . import views, views_barbero, views_panel

app_name = "reservas"

urlpatterns = [
    # Público / cliente
    path("", views.home, name="home"),
    path("servicios/", views.servicios, name="servicios"),
    path("barberos/", views.barberos, name="barberos"),
    path("barberos/<int:pk>/calificar/", views.calificar_barbero, name="calificar_barbero"),
    path("agendar/", views.agendar, name="agendar"),
    path("api/disponibilidad/", views.api_disponibilidad, name="api_disponibilidad"),
    path("mis-citas/", views.mis_citas, name="mis_citas"),
    path("mis-citas/<int:pk>/cancelar/", views.cancelar_cita, name="cancelar_cita"),
    # Barbero
    path("barbero/agenda/", views_barbero.agenda_barbero, name="agenda_barbero"),
    path("citas/<int:pk>/", views_barbero.cita_detalle, name="cita_detalle"),
    path("citas/<int:pk>/estado/", views_barbero.cambiar_estado, name="cambiar_estado"),
    # Panel del administrador
    path("panel/", views_panel.panel, name="panel"),
    path("panel/barberos/", views_panel.barberos_lista, name="panel_barberos"),
    path("panel/barberos/nuevo/", views_panel.barbero_crear, name="panel_barbero_crear"),
    path("panel/barberos/<int:pk>/editar/", views_panel.barbero_editar, name="panel_barbero_editar"),
    path("panel/barberos/<int:pk>/estado/", views_panel.barbero_toggle, name="panel_barbero_toggle"),
    path("panel/barberos/<int:pk>/horario/", views_panel.barbero_horario, name="panel_horario"),
    path(
        "panel/barberos/<int:pk>/dias-libres/<int:dia_pk>/eliminar/",
        views_panel.dia_libre_eliminar,
        name="panel_dia_libre_eliminar",
    ),
    path("panel/servicios/", views_panel.servicios_lista, name="panel_servicios"),
    path("panel/servicios/nuevo/", views_panel.servicio_form, name="panel_servicio_crear"),
    path("panel/servicios/<int:pk>/editar/", views_panel.servicio_form, name="panel_servicio_editar"),
    path("panel/citas/", views_panel.citas_lista, name="panel_citas"),
]
