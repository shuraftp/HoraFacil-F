from datetime import datetime

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Avg, Count, FloatField, OuterRef, Subquery
from django.db.models.functions import Coalesce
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

    def con_calificaciones(self):
        """Agrega a cada barbero `promedio` (0.5 a 5 estrellas, None si no tiene)
        y `total_calificaciones`.

        Se calcula con subconsultas para que no se mezcle con otros Count()
        (por ejemplo, el conteo de citas del panel), que darían números inflados.
        """
        por_barbero = Calificacion.objects.filter(barbero=OuterRef("pk")).order_by().values("barbero")
        return self.annotate(
            promedio=Subquery(
                por_barbero.annotate(p=Avg("puntaje") / 2.0).values("p")[:1], output_field=FloatField()
            ),
            total_calificaciones=Coalesce(
                Subquery(por_barbero.annotate(n=Count("id")).values("n")[:1]), 0
            ),
        )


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

    def resumen_calificaciones(self):
        """{'promedio': 0.5..5 o None, 'total': n} para un solo barbero."""
        return self.calificaciones.aggregate(promedio=Avg("puntaje") / 2.0, total=Count("id"))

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
        NO_ASISTIO = "NO_ASISTIO", "No se presentó"

    class CanceladaPor(models.TextChoices):
        CLIENTE = "CLIENTE", "Cliente"
        BARBERO = "BARBERO", "Barbero"
        ADMIN = "ADMIN", "Administrador"

    # Cambios de estado permitidos para el barbero/administrador.
    # NO_ASISTIO solo se ofrece cuando la hora ya pasó (ver estados_siguientes).
    # NO_ASISTIO -> COMPLETADA permite corregir un error (el cliente sí llegó).
    TRANSICIONES = {
        Estado.PENDIENTE: [Estado.CONFIRMADA, Estado.CANCELADA, Estado.NO_ASISTIO],
        Estado.CONFIRMADA: [Estado.COMPLETADA, Estado.CANCELADA, Estado.NO_ASISTIO],
        Estado.COMPLETADA: [],
        Estado.CANCELADA: [],
        Estado.NO_ASISTIO: [Estado.COMPLETADA],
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
    # Recargo por sanción, fijado al momento de agendar (no se recalcula después)
    recargo = models.PositiveIntegerField("recargo ($)", default=0)
    acepto_condiciones = models.BooleanField("aceptó condiciones de reserva", default=False)
    # Cancelación
    motivo_cancelacion = models.TextField("motivo de cancelación", blank=True)
    cancelada_en = models.DateTimeField(null=True, blank=True)
    cancelada_por = models.CharField(max_length=10, choices=CanceladaPor.choices, blank=True)
    # True si esta cita suma para la sanción (cancelación tardía del cliente o no se presentó)
    cuenta_como_falta = models.BooleanField(default=False)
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
    def total(self):
        return self.servicio.precio + self.recargo

    @property
    def estados_siguientes(self):
        siguientes = self.TRANSICIONES[self.estado]
        if self.es_futura:
            # No se puede marcar "No se presentó" antes de la hora de la cita
            siguientes = [e for e in siguientes if e != self.Estado.NO_ASISTIO]
        return [(e, self.Estado(e).label) for e in siguientes]

    @property
    def color_estado(self):
        return {
            self.Estado.PENDIENTE: "warning",
            self.Estado.CONFIRMADA: "primary",
            self.Estado.COMPLETADA: "success",
            self.Estado.CANCELADA: "secondary",
            self.Estado.NO_ASISTIO: "danger",
        }[self.estado]


class Calificacion(models.Model):
    """Calificación de un cliente a un barbero (0.5 a 5 estrellas, una por cliente).

    El puntaje se guarda como entero de 1 a 10 (medias estrellas), igual que Letterboxd:
    1 = ½ estrella, 5 = 2½ estrellas, 10 = 5 estrellas. Así se evita guardar decimales.
    """

    PUNTAJE_MIN = 1
    PUNTAJE_MAX = 10
    # (valor guardado, estrellas que representa): (1, 0.5), (2, 1.0) ... (10, 5.0)
    OPCIONES = [(v, v / 2) for v in range(PUNTAJE_MIN, PUNTAJE_MAX + 1)]

    barbero = models.ForeignKey(Barbero, on_delete=models.CASCADE, related_name="calificaciones")
    cliente = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="calificaciones"
    )
    puntaje = models.PositiveSmallIntegerField("puntaje (medias estrellas)")
    creada = models.DateTimeField(auto_now_add=True)
    actualizada = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "calificación"
        verbose_name_plural = "calificaciones"
        constraints = [
            # Un cliente solo puede tener UNA calificación por barbero
            models.UniqueConstraint(fields=["barbero", "cliente"], name="calificacion_unica_por_cliente"),
            models.CheckConstraint(
                condition=models.Q(puntaje__gte=1, puntaje__lte=10), name="calificacion_puntaje_1_a_10"
            ),
        ]

    @property
    def estrellas(self):
        return self.puntaje / 2

    def __str__(self):
        return f"{self.cliente} → {self.barbero}: {self.estrellas:g}★"
