from django.contrib.auth.models import AbstractUser
from django.db import models


class Usuario(AbstractUser):
    """Usuario del sistema. El rol define qué puede ver y hacer."""

    class Rol(models.TextChoices):
        CLIENTE = "CLIENTE", "Cliente"
        BARBERO = "BARBERO", "Barbero"
        ADMIN = "ADMIN", "Administrador"

    email = models.EmailField("correo electrónico", unique=True)
    rol = models.CharField(max_length=10, choices=Rol.choices, default=Rol.CLIENTE)
    telefono = models.CharField("teléfono", max_length=20, blank=True)

    class Meta:
        verbose_name = "usuario"
        verbose_name_plural = "usuarios"

    @property
    def es_admin(self):
        return self.rol == self.Rol.ADMIN or self.is_superuser

    @property
    def es_barbero(self):
        return self.rol == self.Rol.BARBERO

    @property
    def es_cliente(self):
        return self.rol == self.Rol.CLIENTE and not self.is_superuser

    @property
    def nombre_visible(self):
        return self.get_full_name() or self.username

    def __str__(self):
        return self.nombre_visible
