from django.conf import settings
from django.http import Http404, JsonResponse, FileResponse
from django.shortcuts import get_object_or_404, render, redirect
from django.template.loader import render_to_string
from django.views.decorators.http import require_POST, require_GET
from django.db.models import Count, Q

from productos.models import Producto, Categoria

from .decorators import tienda_requerida
from .services import agregar_foto, leer_zip, ImagenInvalida
from .models import (
    TiendaConfig,
    Publicacion,
    ProductoImagen,
    CategoriaPublicacion,
)

PRODUCTO_VARIOS_CODIGO = '1010'

def productos_publicables(empresa_id):
    return (
        Producto.objects
        .filter(
            empresa_id=empresa_id,
            categoria__empresa_id=empresa_id,
            activo=True,
            venta_por_caja=False,
        )
        .exclude(codigo=PRODUCTO_VARIOS_CODIGO)
    )

@tienda_requerida
def panel(request):
    empresa_id = request.user.empresa_id

    categorias = (
        Categoria.objects
        .filter(empresa_id=empresa_id)
        .annotate(
            total_productos=Count(
                'producto',
                filter=Q(producto__empresa_id=empresa_id),
                distinct=True
            ),
            productos_publicables=Count(
                'producto',
                filter=(
                    Q(
                        producto__empresa_id=empresa_id,
                        producto__activo=True,
                        producto__venta_por_caja=False
                    )
                    & ~Q(producto__codigo=PRODUCTO_VARIOS_CODIGO)
                ),
                distinct=True
            )
        )
        .order_by('nombre')
    )

    publicaciones_categorias = {
        p.categoria_id: p
        for p in CategoriaPublicacion.objects.filter(
            categoria__empresa_id=empresa_id
        )
    }

    for categoria in categorias:
        categoria.publicacion_tienda_cache = (
            publicaciones_categorias.get(categoria.id)
        )

    total_productos = sum(
        categoria.total_productos
        for categoria in categorias
    )

    return render(
        request,
        'mi_tienda/panel.html',
        {
            'categorias': categorias,
            'total_productos': total_productos,
        }
    )

@require_GET
@tienda_requerida
def cargar_productos_categoria(request, categoria_id):
    empresa_id = request.user.empresa_id

    categoria = get_object_or_404(
        Categoria,
        id=categoria_id,
        empresa_id=empresa_id
    )

    try:
        offset = int(request.GET.get('offset', 0))
        offset = max(0, min(offset, 1000000))
    except (TypeError, ValueError):
        return JsonResponse(
            {'success': False, 'message': 'Paginación inválida.'},
            status=400
        )

    productos = (
        productos_publicables(empresa_id)
        .filter(categoria_id=categoria.id)
        .select_related('publicacion')
        .prefetch_related('imagenes')
        .order_by('nombre', 'id')
    )

    limite = 30

    resultados = list(productos[offset:offset + limite + 1])

    hay_mas = len(resultados) > limite
    resultados = resultados[:limite]

    html = render_to_string(
        'mi_tienda/_productos_categoria.html',
        {
            'productos': resultados,
        },
        request=request
    )

    return JsonResponse({
        'success': True,
        'html': html,
        'hay_mas': hay_mas,
        'siguiente_offset': offset + len(resultados),
    })

@require_GET
@tienda_requerida
def buscar_productos(request):
    empresa_id = request.user.empresa_id
    q = (request.GET.get('q') or '').strip()[:100]

    try:
        offset = int(request.GET.get('offset', 0))
        offset = max(0, min(offset, 1000000))
    except (TypeError, ValueError):
        return JsonResponse(
            {'success': False, 'message': 'Paginación inválida.'},
            status=400
        )

    if len(q) < 2:
        return JsonResponse({
            'success': True,
            'html': '',
            'hay_mas': False,
            'siguiente_offset': 0,
        })

    productos = (
        productos_publicables(empresa_id)
        .filter(
            Q(nombre__icontains=q) |
            Q(codigo__icontains=q) |
            Q(categoria__nombre__icontains=q)
        )
        .select_related('publicacion', 'categoria')
        .prefetch_related('imagenes')
        .order_by('nombre', 'id')
    )

    limite = 30

    resultados = list(productos[offset:offset + limite + 1])

    hay_mas = len(resultados) > limite
    resultados = resultados[:limite]

    html = render_to_string(
        'mi_tienda/_productos_categoria.html',
        {
            'productos': resultados,
            'mostrar_categoria': True,
        },
        request=request
    )

    return JsonResponse({
        'success': True,
        'html': html,
        'hay_mas': hay_mas,
        'siguiente_offset': offset + len(resultados),
    })


@require_GET
@tienda_requerida
def tarjeta_producto(request, producto_id):
    producto = get_object_or_404(
        productos_publicables(request.user.empresa_id)
        .select_related('publicacion', 'categoria')
        .prefetch_related('imagenes'),
        id=producto_id
    )

    html = render_to_string(
        'mi_tienda/_productos_categoria.html',
        {
            'productos': [producto],
            'mostrar_categoria': request.GET.get('mostrar_categoria') == '1',
        },
        request=request
    )

    return JsonResponse({'success': True, 'html': html})

@require_POST
@tienda_requerida
def guardar_categoria(request, categoria_id):
    categoria = get_object_or_404(
        Categoria,
        id=categoria_id,
        empresa_id=request.user.empresa_id
    )

    publicada = request.POST.get('publicada') == '1'

    CategoriaPublicacion.objects.update_or_create(
        categoria=categoria,
        defaults={
            'publicada': publicada,
        }
    )

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({'success': True})

    return redirect('mi_tienda:panel')



@require_POST
@tienda_requerida
def guardar_publicacion(request):
    pid = request.POST.get('producto_id', '')
    if not pid.isdigit():
        raise Http404

    prod = get_object_or_404(
        productos_publicables(request.user.empresa_id),
        id=int(pid)
    )

    try:
        orden = max(0, min(int(request.POST.get('orden') or 0), 9999))
    except ValueError:
        orden = 0

    Publicacion.objects.update_or_create(
        producto=prod,
        defaults={
            'publicado': request.POST.get('publicado') == '1',
            'destacado': request.POST.get('destacado') == '1',
            'descripcion': (request.POST.get('descripcion') or '').strip()[:500],
            'orden': orden,
        }
    )

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({'success': True})

    return redirect('mi_tienda:panel')


@require_POST
@tienda_requerida
def subir_foto(request, producto_id):
    prod = get_object_or_404(productos_publicables(request.user.empresa_id), id=producto_id)
    f = request.FILES.get('foto')
    if not f:
        return JsonResponse({'success': False, 'message': 'Falta el archivo.'}, status=400)
    if prod.imagenes.count() >= settings.TIENDA_MAX_FOTOS:
        return JsonResponse({'success': False, 'message': 'Máximo de fotos alcanzado.'}, status=400)
    try:
        img = agregar_foto(prod, f.read(5 * 1024 * 1024 + 1))
    except ImagenInvalida as e:
        return JsonResponse({'success': False, 'message': str(e)}, status=400)
    return JsonResponse({'success': True, 'id': img.id})

@require_POST
@tienda_requerida
def eliminar_foto(request, imagen_id):
    img = get_object_or_404(ProductoImagen, id=imagen_id,
                            producto__empresa_id=request.user.empresa_id)
    img.imagen.delete(save=False)
    img.miniatura.delete(save=False)
    img.delete()
    return JsonResponse({'success': True})

@require_POST
@tienda_requerida
def subir_zip(request):
    f = request.FILES.get('zip')
    if not f or f.size > 100 * 1024 * 1024:
        return JsonResponse({'success': False, 'message': 'ZIP faltante o mayor a 100 MB.'}, status=400)
    res = {'cargadas': 0, 'sin_producto': [], 'invalidas': [], 'sin_cupo': []}
    qs = productos_publicables(request.user.empresa_id)
    try:
        for codigo, data in leer_zip(f):
            prod = qs.filter(codigo=codigo).first()
            if not prod:
                res['sin_producto'].append(codigo); continue
            if prod.imagenes.count() >= settings.TIENDA_MAX_FOTOS:
                res['sin_cupo'].append(codigo); continue
            try:
                agregar_foto(prod, data); res['cargadas'] += 1
            except ImagenInvalida:
                res['invalidas'].append(codigo)
    except ImagenInvalida as e:
        return JsonResponse({'success': False, 'message': str(e)}, status=400)
    return JsonResponse({'success': True, **res})

@tienda_requerida
def foto_preview(request, imagen_id, tam):
    """Vista previa en el panel: valida empresa y sirve el archivo."""
    img = get_object_or_404(ProductoImagen, id=imagen_id,
                            producto__empresa_id=request.user.empresa_id)
    campo = img.miniatura if tam == 'm' else img.imagen
    r = FileResponse(campo.open('rb'), content_type='image/webp')
    r['Cache-Control'] = 'private, max-age=3600'
    return r
