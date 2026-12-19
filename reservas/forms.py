from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.db import transaction

from usuarios.forms import BootstrapFormMixin

from .models import Barbero, Cita, DiaLibre, HorarioBarbero, Servicio

Usuario = get_user_model()


class CitaForm(BootstrapFormMixin, forms.Form):
    servicio = forms.ModelChoiceField(queryset=Servicio.objects.filter(activo=True))
    barbero = forms.ModelChoiceField(queryset=Barbero.objects.activos())
    fecha = forms.DateField()
    hora = forms.TimeField(error_messages={"required": "Selecciona una hora disponible."})
    notas = forms.CharField(max_length=300, required=False, widget=forms.Textarea)
    acepta_condiciones = forms.BooleanField(
        required=True,
        error_messages={"required": "Debes aceptar las condiciones de reserva y cancelación."},
    )

    def clean(self):
        datos = super().clean()
        servicio, barbero = datos.get("servicio"), datos.get("barbero")
        if servicio and barbero and not barbero.servicios.filter(pk=servicio.pk).exists():
            raise forms.ValidationError(f"{barbero.nombre} no realiza el servicio «{servicio}».")
        return datos


class CancelarCitaForm(forms.Form):
    motivo = forms.CharField(max_length=300, required=False, widget=forms.Textarea)


class ServicioForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Servicio
        fields = ["nombre", "descripcion", "duracion_minutos", "precio", "activo"]
        widgets = {"descripcion": forms.Textarea(attrs={"rows": 3})}

    def clean_duracion_minutos(self):
        duracion = self.cleaned_data["duracion_minutos"]
        if not 10 <= duracion <= 480:
            raise forms.ValidationError("La duración debe estar entre 10 y 480 minutos.")
        return duracion


class BarberoForm(BootstrapFormMixin, forms.Form):
    """Crea o edita un barbero junto con su cuenta de usuario."""

    first_name = forms.CharField(label="Nombre", max_length=150)
    last_name = forms.CharField(label="Apellido", max_length=150)
    username = forms.CharField(label="Nombre de usuario", max_length=150)
    email = forms.EmailField(label="Correo electrónico")
    telefono = forms.CharField(label="Teléfono", max_length=20, required=False)
    password = forms.CharField(
        label="Contraseña", widget=forms.PasswordInput(render_value=False), required=False
    )
    especialidad = forms.CharField(max_length=100, required=False)
    biografia = forms.CharField(
        label="Biografía", required=False, widget=forms.Textarea(attrs={"rows": 3})
    )
    servicios = forms.ModelMultipleChoiceField(
        queryset=Servicio.objects.filter(activo=True),
        widget=forms.CheckboxSelectMultiple,
        required=False,
        label="Servicios que realiza",
    )
    activo = forms.BooleanField(label="Activo (visible para los clientes)", required=False, initial=True)

    def __init__(self, *args, barbero=None, **kwargs):
        self.barbero = barbero
        if barbero is not None:
            u = barbero.usuario
            kwargs.setdefault("initial", {}).update(
                first_name=u.first_name,
                last_name=u.last_name,
                username=u.username,
                email=u.email,
                telefono=u.telefono,
                especialidad=barbero.especialidad,
                biografia=barbero.biografia,
                servicios=barbero.servicios.all(),
                activo=barbero.activo,
            )
        super().__init__(*args, **kwargs)
        if barbero is None:
            self.fields["password"].required = True
        else:
            self.fields["password"].help_text = "Déjala en blanco para mantener la contraseña actual."

    def _otros_usuarios(self):
        qs = Usuario.objects.all()
        if self.barbero is not None:
            qs = qs.exclude(pk=self.barbero.usuario_id)
        return qs

    def clean_username(self):
        username = self.cleaned_data["username"]
        if self._otros_usuarios().filter(username__iexact=username).exists():
            raise forms.ValidationError("Ese nombre de usuario ya está en uso.")
        return username

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if self._otros_usuarios().filter(email__iexact=email).exists():
            raise forms.ValidationError("Ese correo ya está registrado.")
        return email

    def clean_password(self):
        password = self.cleaned_data.get("password")
        if password:
            validate_password(password)
        return password

    @transaction.atomic
    def save(self):
        d = self.cleaned_data
        if self.barbero is None:
            usuario = Usuario(rol=Usuario.Rol.BARBERO)
            barbero = Barbero(usuario=usuario)
        else:
            barbero = self.barbero
            usuario = barbero.usuario
        for campo in ("first_name", "last_name", "username", "email", "telefono"):
            setattr(usuario, campo, d[campo])
        if d.get("password"):
            usuario.set_password(d["password"])
        usuario.save()
        barbero.usuario = usuario
        barbero.especialidad = d["especialidad"]
        barbero.biografia = d["biografia"]
        barbero.activo = d["activo"]
        barbero.save()
        barbero.servicios.set(d["servicios"])
        return barbero


class HorarioSemanalForm(BootstrapFormMixin, forms.Form):
    """Formulario con los 7 días de la semana: trabaja sí/no, hora de inicio y de término."""

    def __init__(self, *args, barbero, **kwargs):
        self.barbero = barbero
        super().__init__(*args, **kwargs)
        existentes = {h.dia_semana: h for h in barbero.horarios.all()}
        time_widget = lambda: forms.TimeInput(format="%H:%M", attrs={"type": "time"})  # noqa: E731
        for dia, _ in HorarioBarbero.DIAS:
            h = existentes.get(dia)
            self.fields[f"trabaja_{dia}"] = forms.BooleanField(
                required=False, initial=bool(h and h.activo)
            )
            self.fields[f"inicio_{dia}"] = forms.TimeField(
                required=False, initial=h.hora_inicio if h else "10:00", widget=time_widget()
            )
            self.fields[f"fin_{dia}"] = forms.TimeField(
                required=False, initial=h.hora_fin if h else "19:00", widget=time_widget()
            )
        # BootstrapFormMixin ya corrió: aplicar clases a los campos recién creados
        for nombre, field in self.fields.items():
            field.widget.attrs["class"] = (
                "form-check-input" if nombre.startswith("trabaja_") else "form-control"
            )

    @property
    def dias(self):
        return [
            (nombre, self[f"trabaja_{dia}"], self[f"inicio_{dia}"], self[f"fin_{dia}"])
            for dia, nombre in HorarioBarbero.DIAS
        ]

    def clean(self):
        datos = super().clean()
        for dia, nombre in HorarioBarbero.DIAS:
            if datos.get(f"trabaja_{dia}"):
                inicio, fin = datos.get(f"inicio_{dia}"), datos.get(f"fin_{dia}")
                if not inicio or not fin:
                    raise forms.ValidationError(f"{nombre}: indica hora de inicio y de término.")
                if inicio >= fin:
                    raise forms.ValidationError(f"{nombre}: la hora de inicio debe ser anterior a la de término.")
        return datos

    @transaction.atomic
    def save(self):
        d = self.cleaned_data
        for dia, _ in HorarioBarbero.DIAS:
            if d.get(f"trabaja_{dia}"):
                HorarioBarbero.objects.update_or_create(
                    barbero=self.barbero,
                    dia_semana=dia,
                    defaults={
                        "hora_inicio": d[f"inicio_{dia}"],
                        "hora_fin": d[f"fin_{dia}"],
                        "activo": True,
                    },
                )
            else:
                HorarioBarbero.objects.filter(barbero=self.barbero, dia_semana=dia).update(activo=False)


class DiaLibreForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = DiaLibre
        fields = ["fecha", "motivo"]
        widgets = {
            "fecha": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
            "motivo": forms.TextInput(attrs={"placeholder": "Vacaciones, feriado, permiso…"}),
        }

    def __init__(self, *args, barbero, **kwargs):
        self.barbero = barbero
        super().__init__(*args, **kwargs)

    def clean_fecha(self):
        fecha = self.cleaned_data["fecha"]
        if DiaLibre.objects.filter(barbero=self.barbero, fecha=fecha).exists():
            raise forms.ValidationError("Ese día ya está marcado como libre.")
        return fecha

    def save(self, commit=True):
        self.instance.barbero = self.barbero
        return super().save(commit)


class FiltroCitasForm(BootstrapFormMixin, forms.Form):
    fecha = forms.DateField(
        required=False, widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"})
    )
    barbero = forms.ModelChoiceField(
        queryset=Barbero.objects.select_related("usuario"), required=False, empty_label="Todos los barberos"
    )
    estado = forms.ChoiceField(
        choices=[("", "Todos los estados")] + list(Cita.Estado.choices), required=False
    )
