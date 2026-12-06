
import re
import uuid

from django.db import models
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator

from .storage import tienda_storage


# ==============================
# VALIDADORES
# ==============================

validar_color = RegexValidator(
    regex=r'^#[0-9A-Fa-f]{6}$',
    message='Color inválido (ej: #1a73e8)'
)

validar_whatsapp = RegexValidator(
    regex=r'^\d{10,15}$',
    message='Solo números con código de país (ej: 5491123456789)'
)


# Dominio: hostname sin protocolo, puerto ni rutas
PATRON_DOMINIO = re.compile(
    r'^(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+(?:[a-z]{2,63}|localhost)$'
)


# ==============================
# RUTAS DE IMÁGENES
# ==============================

def ruta_foto(instance, filename):
    return (
        f"empresa_{instance.producto.empresa_id}/"
        f"productos/{uuid.uuid4().hex}.webp"
    )


def ruta_logo(instance, filename):
    return (
        f"empresa_{instance.empresa_id}/"
        f"logo/{uuid.uuid4().hex}.webp"
    )


# ==============================
# CONFIGURACIÓN DE TIENDA
# ==============================

class TiendaConfig(models.Model):

    empresa = models.OneToOneField(
        'usuarios.Empresa',
        on_delete=models.CASCADE,
        related_name='tienda'
    )

    dominio = models.CharField(
        max_length=255,
        unique=True
    )

    nombre_tienda = models.CharField(max_length=100)

    color_principal = models.CharField(
        max_length=7,
        default='#0d6efd',
        validators=[validar_color]
    )

    whatsapp = models.CharField(
        max_length=30,
        blank=True,
        validators=[validar_whatsapp]
    )

    logo = models.ImageField(
        upload_to=ruta_logo,
        storage=tienda_storage,
        blank=True,
        null=True
    )

    activa = models.BooleanField(default=False)
    permite_carrito = models.BooleanField(default=False)
    permite_pago_online = models.BooleanField(default=False)

    def clean(self):
        super().clean()

        if self.dominio:
            self.dominio = self.dominio.strip().lower()

            if not PATRON_DOMINIO.fullmatch(self.dominio):
                raise ValidationError({
                    'dominio': (
                        'Ingresá un dominio válido, sin http://, '
                        'https://, puerto ni rutas. '
                        'Ejemplo: tienda.midominio.com'
                    )
                })

    def save(self, *args, **kwargs):
        # Normalizamos antes de validar y guardar
        if self.dominio:
            self.dominio = self.dominio.strip().lower()

        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.nombre_tienda} ({self.dominio})"


# ==============================
# PUBLICACIÓN DE PRODUCTOS
# ==============================

class Publicacion(models.Model):

    producto = models.OneToOneField(
        'productos.Producto',
        on_delete=models.CASCADE,
        related_name='publicacion'
    )

    publicado = models.BooleanField(default=True)
    descripcion = models.TextField(blank=True)
    destacado = models.BooleanField(default=False)
    orden = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['orden']

    def __str__(self):
        return self.producto.nombre


# ==============================
# IMÁGENES DE PRODUCTOS
# ==============================

class ProductoImagen(models.Model):

    producto = models.ForeignKey(
        'productos.Producto',
        on_delete=models.CASCADE,
        related_name='imagenes'
    )

    imagen = models.ImageField(
        upload_to=ruta_foto,
        storage=tienda_storage
    )

    miniatura = models.ImageField(
        upload_to=ruta_foto,
        storage=tienda_storage,
        blank=True,
        null=True
    )

    orden = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['orden']

    def __str__(self):
        return f"Imagen de {self.producto.nombre}"


from productos.models import Categoria


class CategoriaPublicacion(models.Model):
    categoria = models.OneToOneField(
        Categoria,
        on_delete=models.CASCADE,
        related_name='publicacion_tienda'
    )
    publicada = models.BooleanField(default=True)
    orden = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['orden', 'categoria__nombre']
        verbose_name = 'Publicación de categoría'
        verbose_name_plural = 'Publicaciones de categorías'

    def __str__(self):
        return self.categoria.nombre