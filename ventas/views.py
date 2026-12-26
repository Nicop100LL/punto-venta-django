from decimal import Decimal, ROUND_HALF_UP
from django.shortcuts import get_object_or_404, render, redirect
from django.contrib.auth.decorators import login_required
from productos.models import Producto
from .models import Venta, DetalleVenta, Cliente
from .forms import VentaForm, DetalleVentaForm
from django.http import JsonResponse
from django.http import HttpResponse
from django.template.loader import get_template
from .models import PagoCliente
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from django.utils.timezone import now
from reportlab.lib.units import cm
import os
from django.utils import timezone
from ventas.services.arca import decidir_arca
from .models import Venta
from django.contrib.auth.decorators import login_required
from django.urls import reverse
from django.utils.http import urlencode
from django.db.models import Sum, Count, Avg
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect
from django.urls import reverse
from decimal import Decimal
from urllib.parse import urlencode
from .forms import VentaForm, DetalleVentaForm
from productos.models import Producto
from .models import DetalleVenta
from django.contrib.auth import get_user_model
from django.shortcuts import render, redirect
from django.urls import reverse
from django.contrib.auth.decorators import login_required
from decimal import Decimal
from urllib.parse import urlencode
from .models import Producto, DetalleVenta
from .forms import VentaForm, DetalleVentaForm
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, get_object_or_404
from .models import Venta
from .forms import ClienteForm
from django.http import JsonResponse
from .models import Producto
import math
from caja.utils import get_caja_abierta
from decimal import Decimal
from urllib.parse import urlencode
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect
from django.urls import reverse
from .models import Producto, DetalleVenta, Cliente
from .forms import VentaForm, DetalleVentaForm
from django.contrib import messages
from .models import Venta, DetalleVenta, Cliente, NotaCredito, DetalleNotaCredito
from ventas.services.arca import decidir_arca
from ventas.models import ComprobanteArca
import json
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.http import require_POST
from presupuestos.models import Presupuesto
from ventas.models import Venta, ComprobanteArca
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from .models import EgresoCaja
import base64
from decimal import Decimal, ROUND_HALF_UP


def _money(valor, decimales=2):
    """1234.5 -> '1.234,50'  |  con decimales=0: 1234.5 -> '1.235'"""
    d = Decimal(valor or 0)
    if decimales == 0:
        d = d.quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    s = f"{d:,.{decimales}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")

def _qty(valor):
    """3.000 -> '3', 1.250 -> '1.25'"""
    return format(Decimal(valor).normalize(), "f")

def _logo_b64(empresa, config):
    """Logo de la empresa (o el de la impresora) en base64, o None."""
    for campo in (empresa.logo, config.logo):
        if campo:
            try:
                with campo.open("rb") as f:
                    return base64.b64encode(f.read()).decode()
            except Exception:
                continue
    return None


@login_required
def ticket_payload(request, venta_id):
    empresa = request.user.empresa
    venta = get_object_or_404(Venta, id=venta_id, empresa=empresa)

    try:
        config = empresa.config_impresora_ticket
    except Exception:
        return JsonResponse({"ok": False, "error": "Sin impresora configurada"}, status=400)

    if not empresa.usa_agente_impresion:
        return JsonResponse({"ok": False, "error": "La empresa no usa agente"}, status=400)

    detalles = list(venta.detalles.select_related("producto"))
    c = []

    # --- Encabezado ---
    logo = _logo_b64(empresa, config)
    if logo:
        c.append({"tipo": "image", "b64": logo})
    c.append({"tipo": "center", "bold": True, "size": "lg", "texto": empresa.nombre})
    if empresa.telefono:
        c.append({"tipo": "text", "texto": ""}) 
        c.append({"tipo": "center", "texto": f"Cel: {empresa.telefono}"})
    c.append({"tipo": "center", "bold": True, "texto": f"Venta #{venta.numero_empresa}"})

    # --- Datos generales ---
    if venta.usuario:
        vendedor = venta.usuario.get_full_name() or venta.usuario.username
    else:
        vendedor = "-"
    c.append({"tipo": "kv", "k": "Fecha:", "v": f"{timezone.localtime(venta.fecha):%d/%m/%Y %H:%M}"})
    c.append({"tipo": "kv", "k": "Vendedor:", "v": vendedor})
    c.append({"tipo": "kv", "k": "Cliente:", "v": venta.cliente.nombre if venta.cliente else "Consumidor Final"})
    c.append({"tipo": "kv", "k": "Pago:", "v": venta.get_tipo_pago_display()})
    if venta.cuenta_corriente:
        c.append({"tipo": "kv", "k": "Cuenta Corriente:", "v": "Si"})
    c.append({"tipo": "line"})

    # --- Productos ---
    c.append({"tipo": "tabla_header"})
    for d in detalles:
        item = {
            "tipo": "item",
            "nombre": d.producto.nombre if d.producto else "Producto",
            "detalle": d.detalle or "",
            "cant": _qty(d.cantidad),
            "pu": _money(d.precio_unitario),
            "sub": _money(d.cantidad * d.precio_unitario),
        }
        if d.producto and d.producto.precio_venta and d.producto.precio_venta > d.precio_unitario:
            pct = (1 - d.precio_unitario / d.producto.precio_venta) * 100
            item["desc"] = f"  Descuento aplicado: -{pct:.0f}%"
        c.append(item)
        if d.metros_totales:
            c.append({"tipo": "text", "texto": f"  {_qty(d.metros_totales)} m2"})
    c.append({"tipo": "line"})

    # --- Totales ---
    subtotal = venta.subtotal if venta.subtotal is not None else venta.total
    c.append({"tipo": "kv", "k": "Subtotal:", "v": f"${_money(subtotal)}"})
    if venta.recargo_monto:
        c.append({"tipo": "kv", "k": f"Recargo {venta.recargo_porcentaje:.0f}%:",
                  "v": f"${_money(venta.recargo_monto)}"})

    total_bultos = sum((d.cantidad_bultos() or 0) for d in detalles if d.es_bulto)
    total_unidades = sum(max(1, int(d.cantidad)) for d in detalles
                         if not d.es_bulto and not d.metros_por_caja)
    if total_bultos:
        c.append({"tipo": "kv", "k": "Bultos:", "v": f"{total_bultos:.0f}"})
    if total_unidades:
        c.append({"tipo": "kv", "k": "Unidades:", "v": f"{total_unidades:.0f}"})

    c.append({"tipo": "line"})
    c.append({"tipo": "row", "bold": True, "size": "lg", "izq": "Total:", "der": f"${_money(venta.total, 0)}"})

    if venta.tipo_pago == "EF" and venta.importe_entregado:
        c.append({"tipo": "line"})
        c.append({"tipo": "kv", "k": "Entregado:", "v": f"${_money(venta.importe_entregado, 0)}"})
        c.append({"tipo": "kv", "k": "Vuelto:", "v": f"${_money(venta.vuelto, 0)}"})

    if venta.nota:
        c.append({"tipo": "line"})
        c.append({"tipo": "kv", "k": "Nota:", "v": venta.nota})

    if config.datos_empresa:
        c.append({"tipo": "line"})
        c.append({"tipo": "center", "texto": config.datos_empresa})
    if config.saludo_final:
        c.append({"tipo": "center", "bold": True, "texto": config.saludo_final})

    return JsonResponse({
        "ok": True,
        "agente": {"puerto": config.agente_puerto, "token": config.agente_token},
        "payload": {
            "ancho_mm": 58 if venta.tipo_comprobante == "58mm" else 80,
            "cortar_papel": config.cortar_papel,
            "abrir_cajon": config.abrir_cajon,
            "contenido": c,
        },
    })
    
RECARGOS_PAGO_CAJA = {
    'EF':  Decimal('0.00'),
    'TR':  Decimal('0.05'),
    'TJ1': Decimal('0.05'),
    'TJ3': Decimal('0.15'),
    'TJ6': Decimal('0.25'),
}

def calcular_total_con_recargo(subtotal: Decimal, tipo_pago: str, usa_venta_por_caja: bool):
    if not usa_venta_por_caja:
        return subtotal, Decimal('0.00'), Decimal('0.00'), subtotal
    pct = RECARGOS_PAGO_CAJA.get(tipo_pago, Decimal('0.00'))
    recargo_monto = (subtotal * pct).quantize(Decimal('0.01'))
    return subtotal, pct * 100, recargo_monto, subtotal + recargo_monto

def recargos_para_template(usa_venta_por_caja: bool) -> str:
    """Un solo lugar que alimenta tanto el <select> como el preview JS."""
    data = {'EF': 0, 'MP': 0, 'DN': 0, 'TJ': 0, 'TR': 0}
    if usa_venta_por_caja:
        data.update({k: float(v * 100) for k, v in RECARGOS_PAGO_CAJA.items()})
    return json.dumps(data)

@login_required
def nueva_venta(request):
    """
    Vista principal de ventas:
    - Maneja carrito por sesión
    - Permite agregar/eliminar productos
    - Guarda cliente en sesión
    - Finaliza venta y actualiza saldo si es cuenta corriente
    """
    PRODUCTO_VARIOS_CODIGO = '1010'


    # =========================
    # CAJA ABIERTA (solo detección)
    # =========================
    caja_abierta = get_caja_abierta(
        request.user,
        request.user.empresa
    )
    # =========================
    # MODAL ABRIR CAJA (solo empleados)
    # =========================
    abrir_modal_caja = False
    if request.user.es_empleado and not caja_abierta:
        abrir_modal_caja = True

        
    # =========================
    # INICIALIZACIÓN DE SESIÓN
    # =========================
    if 'carrito' not in request.session:
        request.session['carrito'] = []

    carrito = request.session['carrito']
    tipo_comprobante = request.session.get('tipo_comprobante', request.user.empresa.formato_ticket)
    tipo_pago = request.session.get('tipo_pago', 'EF')
    cliente_id = request.session.get('cliente_id')
    cuenta_corriente = request.session.get('cuenta_corriente', False)

    # Convertimos cliente_id a int si es válido
    try:
        cliente_id_int = int(cliente_id) if cliente_id not in (None, '', 'None') else None
    except (TypeError, ValueError):
        cliente_id_int = None

    # =========================
    # POST
    # =========================
    if request.method == 'POST':

        # -------------------------
        # GUARDAR CLIENTE EN SESIÓN
        # -------------------------
        cliente_post = request.POST.get('cliente')
        request.session['cliente_id'] = cliente_post if cliente_post not in (None, '', 'None') else None

        # -------------------------
        # GUARDAR CONFIGURACIÓN
        # -------------------------
        if request.POST.get('tipo_pago'):
            tipo_pago = request.POST.get('tipo_pago')
            request.session['tipo_pago'] = tipo_pago

        if request.POST.get('tipo_comprobante'):
            tipo_comprobante = request.POST.get('tipo_comprobante')
            request.session['tipo_comprobante'] = tipo_comprobante

        if 'cuenta_corriente' in request.POST or 'finalizar' in request.POST or 'agregar' in request.POST:
            cuenta_corriente = request.POST.get('cuenta_corriente') == 'on'
            request.session['cuenta_corriente'] = cuenta_corriente

        if request.POST.get('nota') is not None:
            request.session['nota'] = request.POST.get('nota', '')

        # =========================
        # AGREGAR PRODUCTO
        # =========================
        if 'agregar' in request.POST:
            codigo = request.POST.get('codigo')
            cantidad = Decimal(request.POST.get('cantidad', '1'))
            precio_manual = request.POST.get('precio_unitario')

            try:
                producto = Producto.objects.get(
                    codigo=codigo,
                    empresa=request.user.empresa,
                    activo=True
                )

                item = next(
                    (
                        i for i in carrito
                        if i['producto_id'] == producto.id
                        and not i.get('codigo_unico')
                    ),
                    None
                )

                def calcular_precio(cant):
                    if producto.codigo == PRODUCTO_VARIOS_CODIGO and precio_manual:
                        return Decimal(precio_manual), 0, None

                    # =========================
                    # VENTA POR CAJA / M²
                    # =========================
                    if (
                        request.user.empresa.usa_venta_por_caja
                        and producto.venta_por_caja
                        and producto.metros_cuadrados_por_caja
                        and producto.precio_por_m2
                    ):
                        precio_por_caja = (
                            producto.metros_cuadrados_por_caja *
                            producto.precio_por_m2
                        )

                        return precio_por_caja, 0, 'caja'

                    # =========================
                    # VENTA POR BULTO
                    # =========================
                    if (
                        not (
                            request.user.empresa.usa_venta_por_caja
                            and producto.venta_por_caja
                        )
                        and producto.vende_por_bulto
                        and producto.unidades_por_bulto
                        and producto.precio_por_bulto
                        and cant >= producto.unidades_por_bulto
                    ):
                        precio_unitario_bulto = (
                            producto.precio_por_bulto /
                            producto.unidades_por_bulto
                        )

                        return precio_unitario_bulto, 0, 'bulto'

                    # =========================
                    # DESCUENTO
                    # =========================
                    if (
                        producto.aplica_descuento
                        and producto.cantidad_minima_descuento
                        and cant >= producto.cantidad_minima_descuento
                        and producto.precio_descuento_manual
                    ):
                        return producto.precio_descuento_manual, 0, 'descuento'

                    return producto.precio_venta, 0, None

                if item and producto.codigo != PRODUCTO_VARIOS_CODIGO:
                    item['cantidad'] += float(cantidad)

                    precio, descuento, tipo_precio = calcular_precio(
                        item['cantidad']
                    )

                    item['precio_unitario'] = float(precio)
                    item['subtotal'] = (
                        item['cantidad'] *
                        item['precio_unitario']
                    )
                    item['descuento'] = float(descuento)
                    item['tipo_precio'] = tipo_precio
                    item['ahorro_unitario'] = (
                        float(producto.precio_venta - precio)
                        if tipo_precio == 'descuento'
                        else 0
                    )

                    # =========================
                    # DATOS VENTA POR CAJA
                    # =========================
                    if tipo_precio == 'caja':
                        item['venta_por_caja'] = True
                        item['metros_por_caja'] = float(
                            producto.metros_cuadrados_por_caja
                        )
                        item['metros_totales'] = (
                            item['cantidad'] *
                            item['metros_por_caja']
                        )
                        item['precio_m2'] = float(
                            producto.precio_por_m2
                        )
                    else:
                        item.pop('venta_por_caja', None)
                        item.pop('metros_por_caja', None)
                        item.pop('metros_totales', None)
                        item.pop('precio_m2', None)
                else:
                    precio, descuento, tipo_precio = calcular_precio(cantidad)
                    item_dict = {
                        'producto_id': producto.id,
                        'nombre': producto.nombre,
                        'precio_unitario': float(precio),
                        'cantidad': float(cantidad),
                        'subtotal': float(precio * cantidad),
                        'descuento': float(descuento),
                        'tipo_precio': tipo_precio,
                        'ahorro_unitario': (
                            float(producto.precio_venta - precio)
                            if tipo_precio == 'descuento'
                            else 0
                        ),
                        'venta_por_caja': tipo_precio == 'caja',
                    }
                    # =========================
                    # DATOS VENTA POR CAJA
                    # =========================
                    if tipo_precio == 'caja':
                        item_dict['metros_por_caja'] = float(
                            producto.metros_cuadrados_por_caja
                        )
                        item_dict['metros_totales'] = float(
                            cantidad * producto.metros_cuadrados_por_caja
                        )
                        item_dict['precio_m2'] = float(
                            producto.precio_por_m2
                        )
                    if producto.codigo == PRODUCTO_VARIOS_CODIGO:
                        item_dict['codigo_unico'] = request.POST.get('codigo_unico_varios')
                        item_dict['detalle'] = request.POST.get('detalle_varios', '')
                    carrito.append(item_dict)

                request.session['carrito'] = carrito
                request.session.modified = True
                return redirect('nueva_venta')

            except Producto.DoesNotExist:
                messages.error(
                    request,
                    f'Producto no encontrado o inactivo. Código: {codigo}'
                )

        # =========================
        # ELIMINAR PRODUCTO
        # =========================
        elif 'eliminar_codigo_unico' in request.POST:
            codigo_unico = request.POST.get('eliminar_codigo_unico')
            request.session['carrito'] = [
                i for i in carrito if i.get('codigo_unico') != codigo_unico
            ]
            if not request.session['carrito']:
                request.session.pop('presupuesto_origen_id', None)
            request.session.modified = True
            return redirect('nueva_venta')

        elif 'eliminar_codigo' in request.POST:
            # Borrar productos normales por producto_id
            producto_id = int(request.POST.get('eliminar_codigo'))
            request.session['carrito'] = [
                i for i in carrito
                if i['producto_id'] != producto_id or i.get('codigo_unico')
            ]
            if not request.session['carrito']:
                request.session.pop('presupuesto_origen_id', None)
            request.session.modified = True
            return redirect('nueva_venta')


        # =========================
        # FINALIZAR VENTA
        # =========================
        elif 'finalizar' in request.POST:
            print("POST FINALIZAR:", request.POST)
            # 🔒 BLOQUEAR VENTA SIN CAJA solo para empleados
            if request.user.es_empleado and not caja_abierta:
                abrir_modal_caja = True
                venta_form = VentaForm(initial={'cliente': cliente_id_int})
                venta_form.fields['cliente'].queryset = Cliente.objects.filter(
                    empresa=request.user.empresa
                )

                subtotal_carrito = sum(Decimal(str(i['subtotal'])) for i in carrito)
                _, recargo_pct, recargo_monto, total_con_recargo = calcular_total_con_recargo(
                    subtotal_carrito, tipo_pago, request.user.empresa.usa_venta_por_caja
                )

                return render(request, 'ventas/nueva_venta.html', {
                    'venta_form': venta_form,
                    'detalle_form': DetalleVentaForm(),
                    'carrito': carrito,
                    'subtotal_carrito': subtotal_carrito,
                    'recargo_porcentaje': recargo_pct,
                    'recargo_monto': recargo_monto,
                    'total': total_con_recargo,
                    'recargos_json': recargos_para_template(request.user.empresa.usa_venta_por_caja),
                    'tipo_comprobante': tipo_comprobante,
                    'cliente_id': cliente_id_int,
                    'cuenta_corriente': cuenta_corriente,
                    'saldo_cliente': None,
                    'tipo_pago': tipo_pago,
                    'abrir_modal_caja': abrir_modal_caja,
                    'caja_abierta': caja_abierta,
                    'formato_ticket': request.user.empresa.formato_ticket,
                })
            
            venta_form = VentaForm(request.POST)
            venta_form.fields['cliente'].queryset = Cliente.objects.filter(
                empresa=request.user.empresa
            )

            if venta_form.is_valid() and carrito:
                venta = venta_form.save(commit=False)
                venta.nota = request.POST.get('nota', '')
                venta.usuario = request.user
                venta.empresa = request.user.empresa
                
                venta.importe_entregado = (
                    Decimal(request.POST.get('importe_entregado'))
                    if request.POST.get('importe_entregado')
                    else None
                )

                venta.vuelto = (
                    Decimal(request.POST.get('vuelto'))
                    if request.POST.get('vuelto')
                    else None
                )
                
                venta.caja = caja_abierta
                subtotal_carrito = sum(Decimal(str(i['subtotal'])) for i in carrito)

                subtotal, recargo_pct, recargo_monto, total_final = calcular_total_con_recargo(
                    subtotal_carrito, tipo_pago, request.user.empresa.usa_venta_por_caja
                )

                venta.subtotal = subtotal
                venta.recargo_porcentaje = recargo_pct
                venta.recargo_monto = recargo_monto
                venta.total = total_final
                venta.tipo_comprobante = tipo_comprobante
                venta.tipo_pago = tipo_pago
                venta.cuenta_corriente = cuenta_corriente

                # Asignar cliente desde sesión
                cliente = None
                if request.session.get('cliente_id'):
                    try:
                        cliente = Cliente.objects.get(
                            id=int(request.session['cliente_id']),
                            empresa=request.user.empresa
                        )
                        venta.cliente = cliente
                    except Cliente.DoesNotExist:
                        venta.cliente = None

                # Numeración por empresa
                ultima = Venta.objects.filter(
                    empresa=request.user.empresa
                ).order_by('-numero_empresa').first()
                venta.numero_empresa = (ultima.numero_empresa + 1) if ultima else 1

                venta.save()

                presupuesto_id = request.session.pop('presupuesto_origen_id', None)
                if presupuesto_id:
                    Presupuesto.objects.filter(
                        id=presupuesto_id, empresa=request.user.empresa, estado='vigente'
                    ).update(estado='convertido', venta=venta)
                    
                # 🔥 SALDO: UNA SOLA VEZ
                if cuenta_corriente and cliente:
                    cliente.saldo += venta.total
                    cliente.save()
                    
               
                # Detalle y stock
                alertas_stock = []

                for item in carrito:
                    producto = Producto.objects.get(id=item['producto_id'])

                    es_bulto = item.get('tipo_precio') == 'bulto'

                    DetalleVenta.objects.create(
                        venta=venta,
                        producto=producto,
                        cantidad=item['cantidad'],
                        precio_unitario=item['precio_unitario'],
                        precio_compra=producto.precio_compra,
                        detalle=item.get('detalle', ''),
                        es_bulto=es_bulto,
                        unidades_por_bulto=(
                            producto.unidades_por_bulto
                            if es_bulto
                            else None
                        ),

                        # ===== VENTA POR CAJA / M² =====
                        metros_por_caja=item.get('metros_por_caja'),
                        metros_totales=item.get('metros_totales'),
                        precio_m2=item.get('precio_m2'),
                    )

                    if producto.codigo != PRODUCTO_VARIOS_CODIGO:
                        producto.stock_actual -= Decimal(str(item['cantidad']))
                        producto.save()

                        # ⚠️ Verificar alerta de stock bajo
                        if (
                            producto.alerta_stock_bajo and
                            producto.stock_minimo_alerta is not None and
                            producto.stock_actual <= producto.stock_minimo_alerta
                        ):
                            alertas_stock.append({
                                'nombre': producto.nombre,
                                'stock': float(producto.stock_actual),
                            })

                # Guardar alertas en sesión para mostrarlas en el redirect
                request.session['alertas_stock'] = alertas_stock



                # Limpiar sesión
                for key in ('carrito', 'cliente_id', 'tipo_pago', 'tipo_comprobante', 'cuenta_corriente'):
                    request.session.pop(key, None)
                request.session.pop('nota', None)
                # alertas_stock NO se borra acá, se lee y borra en nueva_venta GET
                # Resetear tipo_comprobante al formato configurado en la empresa
                request.session['tipo_comprobante'] = request.user.empresa.formato_ticket

                return redirect(
                    f"{reverse('detalle_venta', args=[venta.id])}?tipo={tipo_comprobante}"
                )

    # =========================
    # GET
    # =========================
    cliente = None
    saldo_cliente = None

    if cliente_id_int:
        try:
            cliente = Cliente.objects.get(id=cliente_id_int, empresa=request.user.empresa)
            saldo_cliente = cliente.saldo
        except Cliente.DoesNotExist:
            pass

    venta_form = VentaForm(initial={'cliente': cliente_id_int})
    venta_form.fields['cliente'].queryset = Cliente.objects.filter(
        empresa=request.user.empresa
    )
    
    if caja_abierta:
        _ventas_caja = Venta.objects.filter(caja=caja_abierta)
        _notas = NotaCredito.objects.filter(
            caja=caja_abierta, estado='aplicada'
        ).select_related('venta')

        _total_ef = _ventas_caja.filter(
            tipo_pago='EF', cuenta_corriente=False
        ).aggregate(t=Sum('total'))['t'] or Decimal('0')

        _nc_ef = sum(
            nc.total for nc in _notas
            if nc.venta.tipo_pago == 'EF' and not nc.venta.cuenta_corriente
        )

        efectivo_esperado  = caja_abierta.monto_inicial + _total_ef - Decimal(str(_nc_ef))
        total_ventas_caja  = _ventas_caja.aggregate(t=Sum('total'))['t'] or Decimal('0')
        total_mp = _ventas_caja.filter(tipo_pago='MP').aggregate(t=Sum('total'))['t'] or Decimal('0')
        total_dn = _ventas_caja.filter(tipo_pago='DN').aggregate(t=Sum('total'))['t'] or Decimal('0')
        total_tj = _ventas_caja.filter(
            tipo_pago__in=['TJ', 'TJ1', 'TJ3', 'TJ6']
        ).aggregate(
            t=Sum('total')
        )['t'] or Decimal('0')
        total_tr = _ventas_caja.filter(tipo_pago='TR').aggregate(t=Sum('total'))['t'] or Decimal('0')
        total_cc = _ventas_caja.filter(cuenta_corriente=True).aggregate(t=Sum('total'))['t'] or Decimal('0')
        total_ef_modal = _total_ef
    else:
        efectivo_esperado = total_ventas_caja = Decimal('0')
        total_mp = total_dn = total_tj = total_tr = total_cc = total_ef_modal = Decimal('0')

    # 👇 SACADO del if/else — esto se calcula SIEMPRE, haya o no caja abierta
    subtotal_carrito = sum(Decimal(str(i['subtotal'])) for i in carrito)
    _, recargo_pct, recargo_monto, total_con_recargo = calcular_total_con_recargo(
        subtotal_carrito, tipo_pago, request.user.empresa.usa_venta_por_caja
    )

    return render(request, 'ventas/nueva_venta.html', {
        'venta_form': venta_form,
        'detalle_form': DetalleVentaForm(),
        'carrito': carrito,
        'subtotal_carrito': subtotal_carrito,      # 👈 lo vas a necesitar en el template (te lo pedí en la respuesta anterior para el bloque de Subtotal/Recargo)
        'recargo_porcentaje': recargo_pct,          # 👈 idem
        'recargo_monto': recargo_monto,             # 👈 idem
        'total': total_con_recargo,
        'recargos_json': recargos_para_template(request.user.empresa.usa_venta_por_caja),
        'tipo_comprobante': tipo_comprobante,
        'cliente_id': cliente_id_int,
        'cuenta_corriente': cuenta_corriente,
        'saldo_cliente': saldo_cliente,
        'tipo_pago': tipo_pago,
        'abrir_modal_caja': abrir_modal_caja,
        'caja_abierta': caja_abierta,
        'efectivo_esperado': efectivo_esperado,
        'total_ventas_caja': total_ventas_caja,
        'total_ef_modal': total_ef_modal,
        'total_mp': total_mp,
        'total_dn': total_dn,
        'total_tj': total_tj,
        'total_tr': total_tr,
        'total_cc': total_cc,
        'formato_ticket': request.user.empresa.formato_ticket, 
    })


from django.contrib.auth import get_user_model
from django.utils import timezone
from django.contrib.auth.decorators import login_required
from .models import Venta

@login_required
def lista_ventas(request):
    Usuario = get_user_model()
    hoy = timezone.localdate()

    # Fechas — por defecto hoy
    fecha_desde = request.GET.get('fecha_desde') or str(hoy)
    fecha_hasta = request.GET.get('fecha_hasta') or str(hoy)

    tipo_pago        = request.GET.get('tipo_pago', '')
    tipo_comprobante = request.GET.get('tipo_comprobante', '')
    estado_arca      = request.GET.get('estado_arca', '')
    usuario_id       = request.GET.get('usuario', '')
    con_nc           = request.GET.get('con_nc', '')

    ventas = Venta.objects.filter(
        empresa=request.user.empresa
    ).select_related(
        'usuario', 'cliente', 'comprobante_arca'
    ).prefetch_related(
        'notas_credito'
    ).order_by('-fecha')

    if fecha_desde:
        ventas = ventas.filter(fecha__date__gte=fecha_desde)
    if fecha_hasta:
        ventas = ventas.filter(fecha__date__lte=fecha_hasta)
    if tipo_pago:
        ventas = ventas.filter(tipo_pago=tipo_pago)
    if tipo_comprobante:
        ventas = ventas.filter(tipo_comprobante=tipo_comprobante)
    if estado_arca:
        ventas = ventas.filter(comprobante_arca__estado=estado_arca)
    if usuario_id:
        ventas = ventas.filter(usuario_id=usuario_id)
    if con_nc:
        ventas = ventas.filter(notas_credito__isnull=False).distinct()

    usuarios = Usuario.objects.filter(empresa=request.user.empresa)

    return render(request, 'ventas/lista_ventas.html', {
        'ventas': ventas,
        'usuarios': usuarios,
        'fecha_desde': fecha_desde,
        'fecha_hasta': fecha_hasta,
        'tipo_pago': tipo_pago,
        'tipo_comprobante': tipo_comprobante,
        'estado_arca': estado_arca,
        'usuario_seleccionado': usuario_id,
        'con_nc': con_nc,
        'tipo_pago_choices': Venta.TIPO_PAGO_CHOICES,  # para el select del template
    })

@login_required
def detalle_venta(request, venta_id):
    venta = get_object_or_404(Venta, id=venta_id, empresa=request.user.empresa)

    # ⚠️ Leer y limpiar alertas de stock de la sesión
    alertas_stock = request.session.pop('alertas_stock', [])
    
    neto = None
    iva = None

    # Determinar template según formato configurado
    if venta.tipo_comprobante == 'a4':
        if request.user.empresa.usa_venta_por_caja:
            template = 'ventas/detalle_ticket_a4_caja.html'
        else:
            template = 'ventas/detalle_ticket_a4.html'

    elif venta.tipo_comprobante == '58mm':
        template = 'ventas/detalle_ticket_58mm.html'

    else:  # 80mm por defecto
        template = 'ventas/detalle_ticket.html'

        # ✅ Contar productos: al menos 1 por línea, más si la cantidad entera >1
    detalles = venta.detalles.all()

    total_unidades = sum(
        max(1, int(item.cantidad))
        for item in detalles
        if not item.es_bulto and not item.metros_por_caja
    )
    
    total_cajas = sum(
        int(item.cantidad)
        for item in detalles
        if item.metros_por_caja
    )

    total_bultos = sum(
        (item.cantidad_bultos() or 0)
        for item in detalles
        if item.es_bulto
    )

    total_metros = sum(
        item.metros_totales or 0
        for item in detalles
        if item.metros_totales
    )

    return render(request, template, {
        'venta': venta,
        'neto': neto,
        'iva': iva,
        'total_unidades': total_unidades,
        'total_bultos': total_bultos,   
        'empresa': request.user.empresa,
        'alertas_stock': alertas_stock,
        'total_metros': total_metros, 
        'total_cajas': total_cajas,
    })

@login_required
def venta_pdf(request, venta_id):
    venta = get_object_or_404(Venta, id=venta_id, empresa=request.user.empresa)
    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename=venta_{venta.id}.pdf'

    p = canvas.Canvas(response, pagesize=A4)
    width, height = A4
    y = height - 2 * cm

    p.setFont("Helvetica-Bold", 16)
    p.drawString(2 * cm, y, f"Factura de Venta #{venta.numero_empresa}")
    y -= 1.5 * cm

    p.setFont("Helvetica", 12)
    p.drawString(2 * cm, y, f"Fecha: {venta.fecha.strftime('%d/%m/%Y %H:%M')}")
    y -= 0.7 * cm
    p.drawString(2 * cm, y, f"Vendedor: {venta.usuario.get_full_name() or venta.usuario.username}")
    y -= 0.7 * cm
    p.drawString(2 * cm, y, f"Cliente: {venta.cliente.nombre if venta.cliente else '-'}")
    y -= 1.2 * cm

    p.setFont("Helvetica-Bold", 11)
    p.drawString(2 * cm, y, "Producto")
    p.drawString(9 * cm, y, "Cantidad")
    p.drawString(12 * cm, y, "Precio Unit.")
    p.drawString(16 * cm, y, "Subtotal")
    y -= 0.5 * cm
    p.line(2 * cm, y, width - 2 * cm, y)
    y -= 0.5 * cm

    p.setFont("Helvetica", 10)
    for item in venta.detalles.all():
        if y < 3 * cm:
            p.showPage()
            y = height - 2 * cm
        p.drawString(2 * cm, y, item.producto.nombre if item.producto else "Producto eliminado")
        p.drawRightString(11 * cm, y, f"{item.cantidad}")
        p.drawRightString(15 * cm, y, f"${item.precio_unitario:.2f}")
        p.drawRightString(19 * cm, y, f"${item.subtotal():.2f}")
        y -= 0.5 * cm

    y -= 1 * cm
    p.setFont("Helvetica-Bold", 12)
    p.drawRightString(19 * cm, y, f"TOTAL: ${venta.total:.2f}")

    p.showPage()
    p.save()
    return response

@login_required
def lista_clientes(request):
    clientes = Cliente.objects.filter(empresa=request.user.empresa)
    return render(request, 'ventas/lista_clientes.html', {'clientes': clientes})

from django.http import JsonResponse

@login_required
def nuevo_cliente(request):
    if request.method == 'POST':
        form = ClienteForm(request.POST)
        if form.is_valid():
            cliente = form.save(commit=False)
            cliente.empresa = request.user.empresa
            cliente.save()
            return JsonResponse({
                'success': True,
                'cliente': {
                    'id': cliente.id,
                    'nombre': cliente.nombre,
                    'cuit': cliente.cuit or '',
                    'condicion_iva': cliente.get_condicion_iva_display(),
                    'direccion': cliente.direccion or '',
                    'saldo': float(cliente.saldo or 0),
                }
            })
        else:
            print(form.errors)
            return JsonResponse({'success': False, 'errors': form.errors}, status=400)
    return JsonResponse({'success': False, 'error': 'Método no permitido'}, status=405)

from django.http import JsonResponse
from .models import Cliente
 
@login_required
def editar_cliente(request):
    if request.method == 'POST':
        try:
            cliente_id = request.POST.get('cliente_id')
            if not cliente_id:
                return JsonResponse({'success': False, 'error': 'ID de cliente no proporcionado'}, status=400)

            cliente = Cliente.objects.get(id=cliente_id, empresa=request.user.empresa)

            cliente.nombre = request.POST.get('nombre', '')
            cliente.cuit = request.POST.get('cuit', '')

            condicion_iva = request.POST.get('condicion_iva', '')
            condiciones_validas = dict(
                Cliente._meta.get_field('condicion_iva').choices
            )

            if condicion_iva not in condiciones_validas:
                return JsonResponse({
                    'success': False,
                    'error': 'La condición frente al IVA no es válida'
                }, status=400)

            cliente.condicion_iva = condicion_iva
            cliente.direccion = request.POST.get('direccion', '')
            cliente.save()

            return JsonResponse({
                'success': True,
                'cliente': {
                    'id': cliente.id,
                    'nombre': cliente.nombre,
                    'cuit': cliente.cuit,
                    'get_condicion_iva_display': cliente.get_condicion_iva_display(),
                    'direccion': cliente.direccion,
                    'saldo': cliente.saldo
                }
            })

        except Cliente.DoesNotExist:
            return JsonResponse({'success': False, 'error': 'Cliente no encontrado'}, status=404)
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)}, status=500)

    return JsonResponse({'success': False, 'error': 'Método no permitido'}, status=405)

@login_required
def obtener_saldo_cliente(request):
    cliente_id = request.GET.get('cliente_id')
    try:
        cliente = Cliente.objects.get(id=cliente_id, empresa=request.user.empresa)
        return JsonResponse({'saldo': float(cliente.saldo)})
    except Cliente.DoesNotExist:
        return JsonResponse({'error': 'Cliente no encontrado'}, status=404)
    
from decimal import Decimal
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from .models import Cliente, PagoCliente  # Asegurate de tener este import

@login_required
def modificar_saldo_cliente(request):
    if request.method == 'POST':
        cliente_id = request.POST.get('cliente_id')
        tipo_pago = request.POST.get('tipo_pago')

        try:
            cliente = Cliente.objects.get(pk=cliente_id, empresa=request.user.empresa)

            monto_pago_realizado = None

            if tipo_pago == "total":
                monto_pago_realizado = cliente.saldo
                cliente.saldo = 0

            elif tipo_pago == "parcial":
                try:
                    monto_pago = Decimal(request.POST.get('monto_pago') or "0")
                except:
                    return JsonResponse({"success": False, "error": "Monto inválido."})

                if monto_pago <= 0:
                    return JsonResponse({"success": False, "error": "El monto debe ser mayor a cero."})

                if monto_pago > cliente.saldo:
                    return JsonResponse({"success": False, "error": "El monto supera el saldo del cliente."})

                cliente.saldo -= monto_pago
                monto_pago_realizado = monto_pago

            else:
                return JsonResponse({"success": False, "error": "Tipo de pago inválido."})

            cliente.save()

            # 🔹 Registrar el pago si hubo uno
            if monto_pago_realizado and monto_pago_realizado > 0:
                PagoCliente.objects.create(
                    cliente=cliente,
                    monto=monto_pago_realizado,
                    usuario=request.user
                )

            return JsonResponse({
                "success": True,
                "cliente": {
                    "id": cliente.id,
                    "saldo": float(cliente.saldo)
                }
            })

        except Cliente.DoesNotExist:
            return JsonResponse({"success": False, "error": "Cliente no encontrado."})
        except Exception as e:
            return JsonResponse({"success": False, "error": str(e)})

    return JsonResponse({"success": False, "error": "Método no permitido."})

@login_required
def historial_pagos_cliente(request, cliente_id):
    pagos = PagoCliente.objects.filter(
        cliente_id=cliente_id, cliente__empresa=request.user.empresa
    ).order_by('-fecha')

    data = [
        {
            'fecha': pago.fecha.strftime('%Y-%m-%d %H:%M'),
            'monto': str(pago.monto),
            'tipo': pago.tipo,
            'usuario': pago.usuario.username if pago.usuario else 'N/A',
        }
        for pago in pagos
    ]
    return JsonResponse({'success': True, 'pagos': data})

@login_required
@require_POST
def eliminar_cliente(request):
    cliente_id = request.POST.get('cliente_id')
    try:
        cliente = Cliente.objects.get(id=cliente_id, empresa=request.user.empresa)
        cliente.delete()
        return JsonResponse({'success': True})
    except Cliente.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Cliente no encontrado'})


@login_required
def estadisticas_ventas(request):
    hoy = now().date()
    inicio_mes = hoy.replace(day=1)

    ventas_mes = Venta.objects.filter(
        fecha__date__gte=inicio_mes,
        fecha__date__lte=hoy,
        empresa=request.user.empresa
    )

    total_ventas = ventas_mes.aggregate(total=Sum('total'))['total'] or 0
    cantidad_ventas = ventas_mes.count()
    ticket_promedio = ventas_mes.aggregate(avg=Avg('total'))['avg'] or 0

    # Agrupamos por día
    ventas_por_dia = (
        ventas_mes.extra({'dia': "DATE(fecha)"}).values('dia')
        .annotate(total=Sum('total'))
        .order_by('dia')
    )

    return render(request, 'ventas/estadisticas.html', {
        'total_ventas': total_ventas,
        'cantidad_ventas': cantidad_ventas,
        'ticket_promedio': ticket_promedio,
        'ventas_por_dia': ventas_por_dia,
    })
    
    # views.py

@login_required
def buscar_producto_por_nombre(request):
    q = request.GET.get('q', '').strip()
    empresa = request.user.empresa  # 🔹 filtramos por empresa

    if len(q) < 2:
        return JsonResponse([], safe=False)

    productos = (
        Producto.objects
        .filter(nombre__icontains=q, empresa=empresa, activo=True)  # 🔹 agregamos empresa
        .order_by('nombre')[:10]  # limitar a 10 resultados
    )

    data = []
    for p in productos:
        data.append({
            'id': p.id,
            'codigo': p.codigo,
            'nombre': p.nombre,
            'precio': float(p.precio_venta),
            'tipo_venta': p.tipo_venta,
        })

    return JsonResponse(data, safe=False)


@login_required
def crear_nota_credito(request, venta_id):
    venta = get_object_or_404(
        Venta,
        id=venta_id,
        empresa=request.user.empresa
    )
    cliente = venta.cliente

    if request.method == 'POST':
        motivo = request.POST.get('motivo', '')

        caja_para_nota = getattr(venta, 'caja', None)
        if caja_para_nota and caja_para_nota.estado != 'abierta':
            caja_para_nota = None

        nota = NotaCredito.objects.create(
            venta=venta,
            cliente=cliente,
            motivo=motivo,
            usuario=request.user,
            caja=caja_para_nota,
            estado='aplicada'
        )

        total_nota = Decimal('0')

        for detalle in venta.detalles.all():
            cant_str = request.POST.get(f'cantidad_{detalle.id}', '0')
            cantidad = Decimal(cant_str or '0')

            if cantidad <= 0:
                continue

            subtotal = detalle.precio_unitario * cantidad

            ya_devuelto = DetalleNotaCredito.objects.filter(
                nota_credito__venta=venta,
                producto=detalle.producto
            ).aggregate(total=Sum('cantidad'))['total'] or Decimal('0')

            if cantidad + ya_devuelto > detalle.cantidad:
                continue

            DetalleNotaCredito.objects.create(
                nota_credito=nota,
                producto=detalle.producto,
                cantidad=cantidad,
                precio_unitario=detalle.precio_unitario,
                subtotal=subtotal
            )
            detalle.producto.stock_actual += cantidad
            detalle.producto.save()

            total_nota += subtotal

        nota.total = total_nota
        nota.save()

        if cliente:
            cliente.saldo -= total_nota
            cliente.save()

        return redirect('detalle_venta', venta_id=venta.id)

    detalles = []
    for detalle in venta.detalles.all():
        ya_devuelto = DetalleNotaCredito.objects.filter(
            nota_credito__venta=venta,
            producto=detalle.producto
        ).aggregate(total=Sum('cantidad'))['total'] or Decimal('0')
        disponible = detalle.cantidad - ya_devuelto

        detalles.append({
            'detalle': detalle,
            'ya_devuelto': ya_devuelto,
            'disponible': disponible
        })

    return render(request, 'ventas/crear_nota_credito.html', {
        'venta': venta,
        'cliente': cliente,
        'detalles': detalles
    })


@login_required
def detalle_nota_credito(request, pk):
    nota = get_object_or_404(
        NotaCredito,
        pk=pk,
        venta__empresa=request.user.empresa
    )

    

    return render(
        request,
        'ventas/detalle_nota_credito.html',
        {
            'nota': nota,
            'empresa': request.user.empresa,
        }
    )


from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from .models import Venta
from impresoras.models import ConfiguracionImpresoraTicket

def enviar_ticket(request, venta_id):
    venta = get_object_or_404(Venta, id=venta_id, empresa=request.user.empresa)

    try:
        config = venta.empresa.config_impresora_ticket
    except ConfiguracionImpresoraTicket.DoesNotExist:
        # Fallback clásico a print()
        return JsonResponse({"status": "fallback"})

    if config.microservicio_url:
        # Aquí harías fetch al microservicio desde Django
        # O desde JS, depende de la arquitectura
        return JsonResponse({"status": "ok"})
    else:
        # No hay microservicio configurado
        return JsonResponse({"status": "fallback"})


from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.contrib.auth.decorators import login_required
from reportlab.lib.pagesizes import mm
from reportlab.pdfgen import canvas
from reportlab.lib.units import mm as mm_unit

from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfbase import pdfdoc

def draw_wrapped_text(canvas, text, x, y, max_width, font="Helvetica", size=8, leading=3):
    canvas.setFont(font, size)

    words = text.split(" ")
    line = ""
    lines = []

    for word in words:
        test = f"{line} {word}".strip()
        if stringWidth(test, font, size) <= max_width:
            line = test
        else:
            lines.append(line)
            line = word

    if line:
        lines.append(line)

    for l in lines:
        canvas.drawString(x, y, l)
        y -= leading * mm

    return y

@login_required
def ticket_pdf_prueba(request, venta_id):
    venta = get_object_or_404(
        Venta,
        id=venta_id,
        empresa=request.user.empresa
    )
    
    MARGEN_IZQ = 1 * mm

    # Tamaño 80mm x alto dinámico
    ancho = 80 * mm
    alto = 300 * mm  # alto grande, luego "se corta solo"

    response = HttpResponse(content_type="application/pdf")
    response["Content-Disposition"] = "inline; filename=ticket_prueba.pdf"

    c = canvas.Canvas(response, pagesize=(ancho, alto))
    y = alto - 10 * mm

    # ===== ENCABEZADO =====
    empresa = venta.empresa
    from reportlab.lib.utils import ImageReader

    if empresa.logo and os.path.exists(empresa.logo.path):
        try:
            img = ImageReader(empresa.logo.path)

            logo_width = 26 * mm
            logo_height = 16 * mm

            c.drawImage(
                img,
                (ancho - logo_width) / 2,
                y - logo_height,
                width=logo_width,
                height=logo_height,
                preserveAspectRatio=True,
                mask='auto'
            )

            y -= logo_height + 3 * mm

        except Exception as e:
            print("Error logo:", e)

    c.setFont("Helvetica-Bold", 10)
    c.drawCentredString(40 * mm, y, empresa.nombre)
    y -= 6 * mm

    c.setFont("Helvetica", 8)
    c.drawCentredString(40 * mm, y, f"Venta #{venta.numero_empresa}")
    y -= 6 * mm

    # ===== DATOS =====
    c.drawString(MARGEN_IZQ, y, f"Fecha: {venta.fecha:%d/%m/%Y %H:%M}")
    y -= 4 * mm

    vendedor = venta.usuario.get_full_name() or venta.usuario.username
    c.drawString(MARGEN_IZQ, y, f"Vendedor: {vendedor}")
    y -= 4 * mm

    cliente = venta.cliente.nombre if venta.cliente else "Consumidor Final"
    c.drawString(MARGEN_IZQ, y, f"Cliente: {cliente}")
    y -= 6 * mm

    # ===== LINEA =====
    c.line(MARGEN_IZQ, y, 75 * mm, y)
    y -= 4 * mm

    # ===== CABECERA PRODUCTOS =====
    c.setFont("Helvetica-Bold", 8)
    c.drawString(MARGEN_IZQ, y, "Prod.")
    c.drawRightString(35 * mm, y, "Cant")
    c.drawRightString(55 * mm, y, "P.Unit")
    c.drawRightString(75 * mm, y, "Subt")
    y -= 4 * mm

    c.line(MARGEN_IZQ, y, 75 * mm, y)
    y -= 3 * mm

    # ===== ITEMS =====
    c.setFont("Helvetica", 8)

    for item in venta.detalles.all():
        nombre = item.producto.nombre if item.producto else "Producto eliminado"
        y_inicial = y

        y = draw_wrapped_text(
            c,
            nombre,
            x=MARGEN_IZQ,
            y=y,
            max_width=23 * mm,  # ancho real columna producto
            font="Helvetica",
            size=8,
            leading=3
        )

        c.drawRightString(35 * mm, y_inicial, str(item.cantidad))
        c.drawRightString(55 * mm, y_inicial, f"{item.precio_unitario:.2f}")
        c.drawRightString(75 * mm, y_inicial, f"{item.subtotal():.2f}")

        y -= 2 * mm  # espacio entre productos

    # ===== TOTALES =====
    y -= 4 * mm
    c.line(MARGEN_IZQ, y, 75 * mm, y)
    y -= 4 * mm

    c.setFont("Helvetica-Bold", 9)
    c.drawRightString(75 * mm, y, f"TOTAL: ${venta.total:.2f}")

    # ===== FIN =====
    c.showPage()

    # METADATA (esto sí es válido)
    c.setAuthor("POS")
    c.setTitle("Ticket de venta")
    

    c.save()

    return response


from django.shortcuts import get_object_or_404, redirect
from django.contrib import messages
from django.views.decorators.http import require_POST
from django.contrib.auth.decorators import login_required

from ventas.models import Venta, ComprobanteArca
from ventas.services.arca import decidir_arca


@require_POST
@login_required
def arca_enviar(request, venta_id):
    venta = get_object_or_404(Venta, id=venta_id, empresa=request.user.empresa)

    decision = decidir_arca(venta)

    if not decision.get("subir_a_arca"):
        messages.warning(request, "Esta venta no requiere ARCA.")
        return redirect("detalle_venta", venta_id=venta.id)

    # ✅ Verificar si ya existe el comprobante
    comprobante, created = ComprobanteArca.objects.get_or_create(
        venta=venta,
        defaults={
            "tipo": decision["tipo"],
            "estado": "pendiente",
        }
    )

    if created:
        messages.success(
            request,
            "Comprobante creado. Pendiente de envío a ARCA."
        )
    else:
        messages.info(
            request,
            "La venta ya tiene un comprobante ARCA. No se creó uno nuevo."
        )

    return redirect("detalle_venta", venta_id=venta.id)



@login_required
@require_POST
def reintentar_arca(request, venta_id):

    venta = get_object_or_404(Venta, id=venta_id, empresa=request.user.empresa)

    if not hasattr(venta, "comprobante_arca"):
        messages.error(request, "La venta no tiene comprobante ARCA.")
        return redirect("detalle_venta", venta_id=venta.id)

    comprobante = venta.comprobante_arca

    if comprobante.estado != "error":
        messages.error(request, "El comprobante no está en estado error.")
        return redirect("detalle_venta", venta_id=venta.id)

    # 👇 AQUÍ VA EL CONTROL DE REINTENTOS
    if not comprobante.puede_reintentar():
        messages.error(request, "Se alcanzó el máximo de intentos.")
        return redirect("detalle_venta", venta_id=venta.id)

    # 🔁 Reset controlado
    comprobante.estado = "pendiente"
    comprobante.mensaje_error = None
    comprobante.save(update_fields=["estado", "mensaje_error"])

    messages.success(request, "Comprobante marcado como pendiente para reintento.")

    return redirect("detalle_venta", venta_id=venta.id)





def landing(request):
    return render(request, 'landing/index.html')


@login_required
@require_POST
def registrar_egreso_ajax(request):
    """
    Registra un egreso desde el modal de nueva_venta.
    - Empleados: solo con caja abierta
    - Dueños/Admin: siempre pueden
    """
    from .models import EgresoCaja
    from caja.utils import get_caja_abierta
    
    caja_abierta = get_caja_abierta(request.user, request.user.empresa)
    
    # Validación empleados
    if request.user.es_empleado and not caja_abierta:
        messages.error(request, 'No puedes registrar egresos sin caja abierta.')
        return redirect('nueva_venta')
    
    try:
        egreso = EgresoCaja.objects.create(
            tipo=request.POST['tipo'],
            concepto=request.POST['concepto'],
            monto=Decimal(request.POST['monto']),
            metodo_pago=request.POST['metodo_pago'],
            proveedor=request.POST.get('proveedor', ''),
            comprobante=request.POST.get('comprobante', ''),
            observaciones=request.POST.get('observaciones', ''),
            caja=caja_abierta,
            usuario=request.user,
            empresa=request.user.empresa
        )
        
        messages.success(request, f'✅ Egreso registrado: ${egreso.monto}')
    except Exception as e:
        messages.error(request, f'Error al registrar egreso: {str(e)}')
    
    return redirect('nueva_venta')

