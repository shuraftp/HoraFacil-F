from datetime import datetime

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


class Servicio(models.Model):
    nombre = models.CharField(max_length=100)
    descripcion = models.TextField("descripción", blank=True)
    duracion_minutos = models.PositiveIntegerField("duración (minutos)", default=30)
    precio = models.PositiveIntegerField("precio ($)")
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre


class BarberoQuerySet(models.QuerySet):
    def activos(self):
        return self.filter(activo=True, usuario__is_active=True)


class Barbero(models.Model):
    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="perfil_barbero"
    )
    especialidad = models.CharField(max_length=100, blank=True)
    biografia = models.TextField("biografía", blank=True)
    servicios = models.ManyToManyField(Servicio, related_name="barberos", blank=True)
    activo = models.BooleanField(default=True)

    objects = BarberoQuerySet.as_manager()

    class Meta:
        ordering = ["usuario__first_name", "usuario__last_name"]

    @property
    def nombre(self):
        return self.usuario.nombre_visible

    @property
    def iniciales(self):
        partes = [self.usuario.first_name, self.usuario.last_name]
        letras = "".join(p[0] for p in partes if p)
        return (letras or self.usuario.username[:2]).upper()

    def __str__(self):
        return self.nombre


class HorarioBarbero(models.Model):
    """Horario semanal de trabajo de un barbero (un registro por día)."""

    DIAS = [
        (0, "Lunes"),
        (1, "Martes"),
        (2, "Miércoles"),
        (3, "Jueves"),
        (4, "Viernes"),
        (5, "Sábado"),
        (6, "Domingo"),
    ]

    barbero = models.ForeignKey(Barbero, on_delete=models.CASCADE, related_name="horarios")
    dia_semana = models.PositiveSmallIntegerField("día", choices=DIAS)
    hora_inicio = models.TimeField()
    hora_fin = models.TimeField()
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ["dia_semana"]
        verbose_name = "horario"
        constraints = [
            models.UniqueConstraint(fields=["barbero", "dia_semana"], name="horario_unico_por_dia")
        ]

    def clean(self):
        if self.hora_inicio and self.hora_fin and self.hora_inicio >= self.hora_fin:
            raise ValidationError("La hora de inicio debe ser anterior a la hora de término.")

    def __str__(self):
        return f"{self.barbero} · {self.get_dia_semana_display()} {self.hora_inicio:%H:%M}-{self.hora_fin:%H:%M}"


class DiaLibre(models.Model):
    """Día puntual en que el barbero no atiende (vacaciones, feriado, permiso)."""

    barbero = models.ForeignKey(Barbero, on_delete=models.CASCADE, related_name="dias_libres")
    fecha = models.DateField()
    motivo = models.CharField(max_length=120, blank=True)

    class Meta:
        ordering = ["fecha"]
        verbose_name = "día libre"
        verbose_name_plural = "días libres"
        constraints = [
            models.UniqueConstraint(fields=["barbero", "fecha"], name="dia_libre_unico")
        ]

    def __str__(self):
        return f"{self.barbero} · {self.fecha:%d-%m-%Y}"


class Cita(models.Model):
    class Estado(models.TextChoices):
        PENDIENTE = "PENDIENTE", "Pendiente"
        CONFIRMADA = "CONFIRMADA", "Confirmada"
        COMPLETADA = "COMPLETADA", "Completada"
        CANCELADA = "CANCELADA", "Cancelada"

    # Cambios de estado permitidos para el barbero/administrador
    TRANSICIONES = {
        Estado.PENDIENTE: [Estado.CONFIRMADA, Estado.CANCELADA],
        Estado.CONFIRMADA: [Estado.COMPLETADA, Estado.CANCELADA],
        Estado.COMPLETADA: [],
        Estado.CANCELADA: [],
    }

    cliente = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="citas"
    )
    barbero = models.ForeignKey(Barbero, on_delete=models.CASCADE, related_name="citas")
    servicio = models.ForeignKey(Servicio, on_delete=models.PROTECT, related_name="citas")
    fecha = models.DateField()
    hora_inicio = models.TimeField()
    hora_fin = models.TimeField()
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.PENDIENTE)
    notas = models.TextField("notas para el barbero", blank=True)
    creada = models.DateTimeField(auto_now_add=True)
    actualizada = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["fecha", "hora_inicio"]
        indexes = [models.Index(fields=["barbero", "fecha"])]

    def __str__(self):
        return f"{self.fecha:%d-%m-%Y} {self.hora_inicio:%H:%M} · {self.cliente} con {self.barbero}"

    @property
    def inicio(self):
        return datetime.combine(self.fecha, self.hora_inicio)

    @property
    def es_futura(self):
        return self.inicio > timezone.localtime().replace(tzinfo=None)

    @property
    def puede_cancelar(self):
        activa = self.estado in (self.Estado.PENDIENTE, self.Estado.CONFIRMADA)
        return activa and self.es_futura

    @property
    def estados_siguientes(self):
        return [(e, self.Estado(e).label) for e in self.TRANSICIONES[self.estado]]

    @property
    def color_estado(self):
        return {
            self.Estado.PENDIENTE: "warning",
            self.Estado.CONFIRMADA: "primary",
            self.Estado.COMPLETADA: "success",
            self.Estado.CANCELADA: "secondary",
        }[self.estado]
