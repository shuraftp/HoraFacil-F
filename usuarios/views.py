from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.shortcuts import redirect, render

from .forms import LoginForm, RegistroForm


def registro(request):
    if request.user.is_authenticated:
        return redirect("usuarios:inicio")
    form = RegistroForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        usuario = form.save()
        login(request, usuario)
        messages.success(request, f"¡Bienvenido/a a HoraFácil, {usuario.first_name}!")
        return redirect("usuarios:inicio")
    return render(request, "usuarios/registro.html", {"form": form})


class IngresarView(LoginView):
    template_name = "usuarios/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True


@login_required
def inicio(request):
    """Redirige a cada usuario a su pantalla principal según su rol."""
    usuario = request.user
    if usuario.es_admin:
        return redirect("reservas:panel")
    if usuario.es_barbero:
        return redirect("reservas:agenda_barbero")
    return redirect("reservas:servicios")
