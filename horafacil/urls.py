from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "HoraFácil · Administración"
admin.site.site_title = "HoraFácil"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("cuenta/", include("usuarios.urls")),
    path("", include("reservas.urls")),
]
