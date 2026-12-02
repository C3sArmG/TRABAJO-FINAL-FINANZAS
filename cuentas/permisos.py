"""Control de acceso por rol y por tienda. Lo usan todas las pantallas.

Ejemplo de una vista del administrador del negocio:

    @rol_requerido(Usuario.Rol.ADMIN_NEGOCIO)
    def detalle_cliente(request, pk):
        cliente = get_object_or_404(de_la_tienda(Cliente.objects.all(), request), pk=pk)
        ...

Si el cliente es de otra tienda, `get_object_or_404` responde 404.
"""
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied


def rol_requerido(*roles):
    """Exige sesión iniciada y que el usuario tenga uno de los roles indicados."""

    def decorador(vista):
        @wraps(vista)
        @login_required
        def envoltura(request, *args, **kwargs):
            if request.user.rol not in roles:
                raise PermissionDenied
            return vista(request, *args, **kwargs)

        return envoltura

    return decorador


def de_la_tienda(queryset, request, campo="tienda"):
    """Limita un queryset a la tienda del usuario.

    `campo` es la ruta hasta la tienda, por ejemplo "cliente__tienda" para una
    compra. El administrador del sistema no tiene tienda: no ve datos de negocio.
    """
    if request.tienda is None:
        raise PermissionDenied
    return queryset.filter(**{campo: request.tienda})
