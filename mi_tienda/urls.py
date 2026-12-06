# mi_tienda/urls.py
from django.urls import path
from . import views
app_name = 'mi_tienda'
urlpatterns = [
    path('', views.panel, name='panel'),
    path('publicar/', views.guardar_publicacion, name='guardar_publicacion'),
    path('producto/<int:producto_id>/foto/', views.subir_foto, name='subir_foto'),
    path('foto/<int:imagen_id>/eliminar/', views.eliminar_foto, name='eliminar_foto'),
    path('img/<int:imagen_id>/<str:tam>/', views.foto_preview, name='foto_preview'),
    path('zip/', views.subir_zip, name='subir_zip'),
    # path('configuracion/', ...)
    path(
        'categoria/<int:categoria_id>/guardar/',
        views.guardar_categoria,
        name='guardar_categoria'
    ),
]