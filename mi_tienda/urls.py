from django.urls import path
from . import views

app_name = 'mi_tienda'

urlpatterns = [
    path('', views.panel, name='panel'),

    path(
        'categoria/<int:categoria_id>/productos/',
        views.cargar_productos_categoria,
        name='cargar_productos_categoria'
    ),

    path('publicar/', views.guardar_publicacion, name='guardar_publicacion'),

    path(
        'producto/<int:producto_id>/foto/',
        views.subir_foto,
        name='subir_foto'
    ),

    path(
        'foto/<int:imagen_id>/eliminar/',
        views.eliminar_foto,
        name='eliminar_foto'
    ),

    path(
        'img/<int:imagen_id>/<str:tam>/',
        views.foto_preview,
        name='foto_preview'
    ),

    path('zip/', views.subir_zip, name='subir_zip'),
    
    path('buscar/', views.buscar_productos, name='buscar_productos'),

    path(
        'categoria/<int:categoria_id>/guardar/',
        views.guardar_categoria,
        name='guardar_categoria'
    ),
    path(
        'producto/<int:producto_id>/tarjeta/',
        views.tarjeta_producto,
        name='tarjeta_producto'
    ),
]