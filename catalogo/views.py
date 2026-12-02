"""Productos de la tienda (t7): lista, alta, edición y baja lógica."""
from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from auditoria.models import Auditoria
from auditoria.servicios import instantanea, registrar
from cuentas.models import Usuario
from cuentas.permisos import de_la_tienda, rol_requerido

from .forms import ProductoForm
from .models import Producto

CAMPOS_PRODUCTO = [
    "tienda", "codigo_producto", "descripcion", "marca", "proveedor", "unidad_medida",
    "imagen", "precio_contado", "precio_lista", "modalidad_venta", "estado",
]
NEGOCIO = Usuario.Rol.ADMIN_NEGOCIO


@rol_requerido(NEGOCIO)
def productos(request):
    lista = de_la_tienda(Producto.objects.all(), request).order_by("estado", "descripcion")
    return render(request, "catalogo/productos.html", {"productos": lista})


@rol_requerido(NEGOCIO)
def nuevo_producto(request):
    form = ProductoForm(request.POST or None, request.FILES or None, tienda=request.tienda)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            producto = form.save()
            registrar(
                request.user, "producto", Auditoria.Operacion.INSERT, producto.pk,
                despues=instantanea(producto, CAMPOS_PRODUCTO),
            )
        messages.success(request, f"Producto «{producto}» registrado.")
        return redirect("catalogo:productos")
    return _formulario(request, form, "Nuevo producto", "Registrar producto")


@rol_requerido(NEGOCIO)
def editar_producto(request, pk):
    producto = get_object_or_404(de_la_tienda(Producto.objects.all(), request), pk=pk)
    antes = instantanea(producto, CAMPOS_PRODUCTO)
    form = ProductoForm(
        request.POST or None, request.FILES or None, instance=producto, tienda=request.tienda
    )
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            form.save()
            registrar(
                request.user, "producto", Auditoria.Operacion.UPDATE, producto.pk,
                antes=antes, despues=instantanea(producto, CAMPOS_PRODUCTO),
            )
        messages.success(request, f"Producto «{producto}» actualizado.")
        return redirect("catalogo:productos")
    return _formulario(request, form, f"Editar «{producto}»", "Guardar cambios")


def _formulario(request, form, titulo, boton):
    return render(request, "formulario.html", {
        "titulo": titulo,
        "formularios": [("", form)],
        "volver": reverse("catalogo:productos"),
        "boton": boton,
    })


def _cambiar_estado(request, pk, estado, mensaje):
    producto = get_object_or_404(de_la_tienda(Producto.objects.all(), request), pk=pk)
    if producto.estado != estado:
        antes = instantanea(producto, CAMPOS_PRODUCTO)
        with transaction.atomic():
            producto.estado = estado
            producto.save(update_fields=["estado"])
            registrar(
                request.user, "producto", Auditoria.Operacion.UPDATE, producto.pk,
                antes=antes, despues=instantanea(producto, CAMPOS_PRODUCTO),
            )
        messages.success(request, mensaje.format(producto=producto))
    return redirect("catalogo:productos")


@require_POST
@rol_requerido(NEGOCIO)
def baja_producto(request, pk):
    return _cambiar_estado(
        request, pk, Producto.Estado.BAJA,
        "Producto «{producto}» dado de baja: ya no se puede vender.",
    )


@require_POST
@rol_requerido(NEGOCIO)
def reactivar_producto(request, pk):
    return _cambiar_estado(request, pk, Producto.Estado.ACTIVO, "Producto «{producto}» reactivado.")
