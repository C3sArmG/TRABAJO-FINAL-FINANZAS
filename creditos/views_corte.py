"""Pantallas de corte y pagos (t9): proceso diario, estados de cuenta y registro del pago."""
from datetime import date

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from cuentas.models import Usuario
from cuentas.permisos import de_la_tienda, rol_requerido

from .corte import PagoRechazado, calcular_deuda, detalle_estado, proceso_diario, registrar_pago
from .forms import PagoForm, ProcesoDiarioForm
from .models import EstadoCuenta

NEGOCIO = Usuario.Rol.ADMIN_NEGOCIO


@rol_requerido(NEGOCIO)
def cortes(request):
    """Lista de estados de cuenta de la tienda y botón del proceso diario."""
    form = ProcesoDiarioForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        fecha = form.cleaned_data["fecha"]
        # Hoy, el corte solo se genera después de la hora de corte; un día pasado ya terminó.
        momento = timezone.now() if fecha == timezone.localdate() else None
        resultado = proceso_diario(fecha, tienda=request.tienda, momento=momento, usuario=request.user)
        messages.success(
            request,
            f"Proceso del {fecha:%d/%m/%Y}: {len(resultado.generados)} estado(s) de cuenta "
            f"generado(s) y {len(resultado.a_mora)} pasado(s) a mora.",
        )
        return redirect("creditos:cortes")
    estados = de_la_tienda(
        EstadoCuenta.objects.select_related("cliente"), request, campo="cliente__tienda"
    ).order_by("-fecha_corte", "cliente__apellidos")
    filtro = request.GET.get("estado")
    if filtro in EstadoCuenta.Estado.values:
        estados = estados.filter(estado=filtro)
    return render(request, "creditos/cortes.html", {
        "form": form, "estados": estados, "filtro": filtro, "opciones": EstadoCuenta.Estado.choices,
    })


def _fecha_o_hoy(texto):
    try:
        return date.fromisoformat(texto)
    except (TypeError, ValueError):
        return timezone.localdate()


@rol_requerido(NEGOCIO)
def estado_cuenta(request, pk):
    """Detalle del estado de cuenta y, si falta pagarlo, el pago total con su mora."""
    estado = get_object_or_404(
        de_la_tienda(EstadoCuenta.objects.select_related("cliente"), request, campo="cliente__tienda"),
        pk=pk,
    )
    pagado = estado.estado == EstadoCuenta.Estado.PAGADO
    form = deuda = None
    fecha = timezone.localdate()
    if not pagado:
        form = PagoForm(request.POST or None)
        if request.method == "POST" and form.is_valid():
            datos = form.cleaned_data
            fecha = datos["fecha_pago"]
            if request.POST.get("accion") == "pagar" and datos["monto"] is None:
                form.add_error("monto", "Escribe el monto pagado.")
            elif request.POST.get("accion") == "pagar":
                try:
                    registrar_pago(
                        estado, fecha, datos["monto"], datos["medio_pago"], request.user
                    )
                except PagoRechazado as error:
                    form.add_error(None, str(error))
                else:
                    messages.success(request, "Pago registrado.")
                    return redirect("creditos:estado_cuenta", pk=estado.pk)
        elif request.method == "POST":
            fecha = _fecha_o_hoy(request.POST.get("fecha_pago"))
        deuda = calcular_deuda(estado, fecha)
        if request.method == "GET" or (form.is_valid() and request.POST.get("accion") != "pagar"):
            # Al abrir o al "Calcular", se propone el total exacto para esa fecha.
            medio = form.cleaned_data["medio_pago"] if form.is_bound and form.is_valid() else None
            form = PagoForm(initial={"fecha_pago": fecha, "monto": deuda.total, "medio_pago": medio})
    compras, cuotas = detalle_estado(estado)
    return render(request, "creditos/estado_cuenta.html", {
        "estado": estado, "compras": compras, "cuotas": cuotas, "deuda": deuda,
        "fecha": fecha, "form": form, "pago": getattr(estado, "pago", None) if pagado else None,
    })
