from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect

from .models import Usuario

_CHEQUEOS = {
    Usuario.Rol.ADMIN: lambda u: u.es_admin,
    Usuario.Rol.BARBERO: lambda u: u.es_barbero,
    Usuario.Rol.CLIENTE: lambda u: u.es_cliente,
}


def rol_requerido(*roles):
    """Permite el acceso a la vista solo a usuarios con alguno de los roles indicados."""

    def decorator(vista):
        @wraps(vista)
        @login_required
        def _envuelta(request, *args, **kwargs):
            if any(_CHEQUEOS[rol](request.user) for rol in roles):
                return vista(request, *args, **kwargs)
            messages.error(request, "No tienes permisos para acceder a esa sección.")
            return redirect("usuarios:inicio")

        return _envuelta

    return decorator
