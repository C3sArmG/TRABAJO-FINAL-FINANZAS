"""Pantalla "Nueva compra" (t8)."""
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from cuentas.models import Usuario
from cuentas.permisos import de_la_tienda, rol_requerido

from .forms import CompraForm, LineasFormSet
from .models import Compra
from .moneda import formatear_soles
from .servicios import (
    MENSAJE_SIN_REVISAR,
    CompraRechazada,
    CompraIdenticaReciente,
    VistaPreviaDesactualizada,
    huella,
    mensaje_compra_identica,
    registrar_compra,
    resumen_de_compra,
    resumen_de_credito,
    simular_compra,
)

PREFIJO_LINEAS = "lineas"
CLAVE_HUELLA = "nueva_compra_huella"


def _mensaje_exito(compra):
    if compra.modalidad_pago == Compra.Modalidad.CUOTAS:
        pago = f"{compra.n_cuotas} cuotas de {formatear_soles(compra.cuota_fija)}"
    else:
        total = compra.importe + compra.interes_compensatorio
        pago = f"total a pagar {formatear_soles(total)} el {compra.fecha_pago:%d/%m/%Y}"
    importe = formatear_soles(compra.importe)
    return f"Compra N.º {compra.pk} registrada: importe {importe}, {pago}."


def _resumen_del_cliente(request, form):
    """Límite, saldo y disponible del cliente elegido, para mostrarlos junto al
    selector. Solo si es un cliente válido de la tienda (el campo ya filtra por
    tienda); cualquier otro id se ignora para no filtrar datos ajenos."""
    if request.method == "POST":
        # Hay cliente aunque otros campos tengan errores o la compra se rechace.
        cliente = form.cleaned_data.get("cliente")
        fecha_hora = form.cleaned_data.get("fecha_hora")
        fecha = timezone.localtime(fecha_hora).date() if fecha_hora else timezone.localdate()
    else:
        try:
            cliente = form.fields["cliente"].queryset.filter(pk=request.GET.get("cliente")).first()
        except (ValueError, TypeError):  # id que no es un número
            cliente = None
        if cliente is not None:
            form.initial["cliente"] = cliente.pk  # queda elegido en el selector
        fecha = timezone.localdate()
    return resumen_de_credito(cliente, fecha) if cliente else None


def _entero_o_none(valor):
    """El pk de `confirmar_identica` si es un entero; cualquier otra cosa se ignora."""
    try:
        return int(valor)
    except (TypeError, ValueError):
        return None


def _previsualizar(request, argumentos):
    """Calcula la vista previa y deja su huella en la sesión para la confirmación."""
    simulacion = simular_compra(*argumentos)
    request.session[CLAVE_HUELLA] = huella(simulacion)
    return simulacion


def _previsualizar_o_none(request, argumentos):
    """Como `_previsualizar`, pero None si la compra ya no es válida (sin botón de confirmar)."""
    try:
        return _previsualizar(request, argumentos)
    except CompraRechazada:
        return None


def _confirmar_sin_revisar(request, form, argumentos):
    """Confirmación sin vista previa en sesión (doble envío, o se retiró con otra
    petición): no se guarda; se muestra la vista previa actual para revisarla.

    Aquí cae el doble clic en "Confirmar" cuando la primera petición ya retiró la
    huella de la sesión: esta segunda no llega a `registrar_compra`, así que no puede
    guardar nada. Si ya hay una compra idéntica reciente, el aviso de esa vista
    previa explica el caso ("ya se registró"): el servicio no rechaza por límite
    una vista previa con idéntica (ver `_verificar_limite`). Si la vista previa se
    rechaza por otro motivo, `_procesar_compra` muestra ese rechazo.
    """
    simulacion = _previsualizar(request, argumentos)
    if simulacion.identica_reciente is None:
        form.add_error(None, MENSAJE_SIN_REVISAR)
    return simulacion


def _procesar_compra(request, form, lineas, revisada):
    """Previsualiza o confirma una compra con datos válidos.

    Devuelve (simulacion, compra): `compra` solo si se registró; `simulacion`
    es la vista previa a mostrar (None si no hay una válida).
    """
    datos = form.cleaned_data
    argumentos = (
        datos["cliente"], lineas.lineas(), datos["modalidad"],
        datos["n_cuotas"], datos["fecha_hora"],
    )
    try:
        if request.POST.get("accion") != "confirmar":
            return _previsualizar(request, argumentos), None
        # Doble envío, caso 1 (uno tras otro): la primera confirmación ya retiró la
        # huella de la sesión (ver `nueva_compra`), así que la segunda llega sin ella y
        # cae aquí: no guarda, solo muestra la vista previa para revisarla.
        if revisada is None:
            return _confirmar_sin_revisar(request, form, argumentos), None
        # El servicio recalcula y compara con lo revisado bajo el bloqueo del
        # cliente, con datos que ya no pueden cambiar.
        #
        # Doble envío, caso 2 (a la vez): ambas peticiones pudieron leer la huella antes
        # de que alguna la retirara y llegan hasta aquí. El bloqueo del cliente las
        # pone en fila: la segunda encuentra la compra recién creada por la primera,
        # que no es la que ella confirmó (`confirmar_identica` vacío o de otra pk), y
        # lanza CompraIdenticaReciente. Por eso nunca se guardan dos compras de un doble clic.
        compra = registrar_compra(
            *argumentos, usuario=request.user, huella_revisada=revisada,
            confirmar_identica=_entero_o_none(request.POST.get("confirmar_identica")),
        )
        return None, compra
    except CompraIdenticaReciente as error:
        # Apareció una idéntica después de la vista previa (o es el doble envío
        # simultáneo del caso 2): no se guarda; la vista previa actual lleva el aviso
        # y el botón "Sí, registrar otra", que ya confirma conociendo esa compra.
        simulacion = _previsualizar_o_none(request, argumentos)
        if simulacion is None:  # sin vista previa válida, el error es el propio aviso
            form.add_error(None, str(error))
        return simulacion, None
    except VistaPreviaDesactualizada as error:
        # Lo calculado ahora difiere de lo revisado: se muestra la vista previa
        # actual (si aún es válida) para que la persona la revise de nuevo.
        form.add_error(None, str(error))
        return _previsualizar_o_none(request, argumentos), None
    except CompraRechazada as error:
        form.add_error(None, str(error))
        return None, None  # sin vista previa válida no hay botón de confirmar


@rol_requerido(Usuario.Rol.ADMIN_NEGOCIO)
def nueva_compra(request):
    simulacion = None
    # Una vista previa sirve para una sola confirmación y solo si se confirma
    # enseguida: se retira siempre (también en GET). Esto no es atómico, así que
    # no evita por sí solo la doble confirmación concurrente; de eso se encarga
    # `registrar_compra` avisando de la compra idéntica bajo el bloqueo del cliente.
    revisada = request.session.pop(CLAVE_HUELLA, None)
    if request.method == "POST":
        form = CompraForm(request.POST, request=request)
        lineas = LineasFormSet(
            request.POST, prefix=PREFIJO_LINEAS, form_kwargs={"request": request}
        )
        # Se validan ambos para mostrar todos los errores de una vez.
        form_valido, lineas_valido = form.is_valid(), lineas.is_valid()
        if form_valido and lineas_valido:
            simulacion, compra = _procesar_compra(request, form, lineas, revisada)
            if compra is not None:
                messages.success(request, _mensaje_exito(compra))
                # PRG (redirigir tras guardar): F5 no reenvía el POST ni duplica la compra.
                return redirect("creditos:resumen_compra", pk=compra.pk)
    else:
        form = CompraForm(request=request)
        lineas = LineasFormSet(prefix=PREFIJO_LINEAS, form_kwargs={"request": request})
    identica = simulacion.identica_reciente if simulacion else None
    return render(
        request,
        "creditos/nueva_compra.html",
        {
            "form": form, "lineas": lineas, "simulacion": simulacion,
            "credito": _resumen_del_cliente(request, form),
            "identica": identica,
            "aviso_identica": mensaje_compra_identica(identica) if identica else "",
        },
    )


@rol_requerido(Usuario.Rol.ADMIN_NEGOCIO)
def resumen_compra(request, pk):
    """Hoja resumen de una compra ya registrada (solo lectura), con lo guardado.

    Es la hoja que exige el art. 18 de la Res. SBS 8181-2012 al registrar el crédito.
    t10 puede reutilizar o reemplazar esta pantalla (cronograma para el cliente).
    """
    compra = get_object_or_404(
        de_la_tienda(
            Compra.objects.select_related("cliente", "condicion"), request, campo="cliente__tienda"
        ),
        pk=pk,
    )
    return render(request, "creditos/resumen_compra.html", {"resumen": resumen_de_compra(compra)})
