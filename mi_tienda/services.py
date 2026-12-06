import io
import os
import warnings
import zipfile

from pathlib import PurePosixPath

from PIL import Image, ImageOps, UnidentifiedImageError

from django.core.files.base import ContentFile
from django.db.models import Max

from .models import ProductoImagen


# Límites de seguridad
MAX_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 25_000_000

FORMATOS = {'JPEG', 'PNG', 'WEBP'}

ZIP_MAX_ARCHIVOS = 200
ZIP_MAX_ENTRADAS = 250
ZIP_MAX_TOTAL = 300 * 1024 * 1024
ZIP_MAX_COMPRIMIDO = 100 * 1024 * 1024


class ImagenInvalida(Exception):
    pass


def _webp(img, lado, calidad=80):
    imagen = img.copy()
    imagen.thumbnail(
        (lado, lado),
        Image.Resampling.LANCZOS
    )

    buffer = io.BytesIO()
    imagen.save(
        buffer,
        format='WEBP',
        quality=calidad,
        method=6
    )

    return buffer.getvalue()


def procesar_imagen(data):
    """
    Valida una imagen real y genera:
    - Imagen principal: máximo 1200 x 1200.
    - Miniatura: máximo 400 x 400.

    Se eliminan metadatos EXIF al convertirla.
    """

    if not data or len(data) > MAX_BYTES:
        raise ImagenInvalida(
            'La imagen está vacía o supera los 5 MB.'
        )

    try:
        # Evita que imágenes con dimensiones desmesuradas
        # generen advertencias ignoradas por Pillow.
        with warnings.catch_warnings():
            warnings.simplefilter(
                'error',
                Image.DecompressionBombWarning
            )

            imagen = Image.open(io.BytesIO(data))

            if imagen.format not in FORMATOS:
                raise ImagenInvalida(
                    'Formato no permitido. Use JPG, PNG o WEBP.'
                )

            if imagen.width * imagen.height > MAX_PIXELS:
                raise ImagenInvalida(
                    'La resolución de la imagen es demasiado grande.'
                )

            imagen.verify()

            # verify() invalida el objeto: hay que abrirlo nuevamente.
            imagen = Image.open(io.BytesIO(data))

            imagen = ImageOps.exif_transpose(imagen)
            imagen.load()

            if imagen.mode in ('RGBA', 'LA', 'P'):
                imagen = imagen.convert('RGBA')
            else:
                imagen = imagen.convert('RGB')

            grande = _webp(imagen, 1200)
            miniatura = _webp(imagen, 400)

            return grande, miniatura

    except ImagenInvalida:
        raise

    except (
        UnidentifiedImageError,
        OSError,
        SyntaxError,
        ValueError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ):
        raise ImagenInvalida(
            'El archivo no es una imagen válida o está dañado.'
        )


def agregar_foto(producto, data):
    """
    Procesa y guarda la foto principal y su miniatura.

    Si falla cualquiera de los guardados, elimina los archivos
    que hayan llegado a crearse para evitar archivos huérfanos.
    """

    grande, miniatura = procesar_imagen(data)

    orden = (
        producto.imagenes.aggregate(
            m=Max('orden')
        )['m'] or 0
    ) + 1

    obj = ProductoImagen(
        producto=producto,
        orden=orden
    )

    try:
        obj.imagen.save(
            'foto.webp',
            ContentFile(grande),
            save=False
        )

        obj.miniatura.save(
            'miniatura.webp',
            ContentFile(miniatura),
            save=False
        )

        obj.save()

        return obj

    except Exception:
        # Si el archivo principal o la miniatura llegaron a guardarse,
        # intentamos eliminarlos antes de propagar el error.
        try:
            if obj.imagen:
                obj.imagen.delete(save=False)
        except Exception:
            pass

        try:
            if obj.miniatura:
                obj.miniatura.delete(save=False)
        except Exception:
            pass

        raise


def leer_zip(archivo):
    """
    Lee imágenes de un ZIP.

    Devuelve pares:
        (codigo_producto, bytes_imagen)

    No extrae archivos al disco.
    """

    try:
        zf = zipfile.ZipFile(archivo)
    except (zipfile.BadZipFile, OSError):
        raise ImagenInvalida('El archivo ZIP no es válido.')

    with zf:
        entradas = zf.infolist()

        if len(entradas) > ZIP_MAX_ENTRADAS:
            raise ImagenInvalida(
                'El ZIP contiene demasiadas entradas.'
            )

        archivos = [
            info for info in entradas
            if not info.is_dir()
        ]

        if len(archivos) > ZIP_MAX_ARCHIVOS:
            raise ImagenInvalida(
                'El ZIP no puede contener más de 200 archivos.'
            )

        total_comprimido = sum(
            info.compress_size for info in archivos
        )

        total_declarado = sum(
            info.file_size for info in archivos
        )

        if total_comprimido > ZIP_MAX_COMPRIMIDO:
            raise ImagenInvalida(
                'El ZIP comprimido supera los 100 MB.'
            )

        if total_declarado > ZIP_MAX_TOTAL:
            raise ImagenInvalida(
                'El contenido del ZIP supera los 300 MB.'
            )

        total_leido = 0

        for info in archivos:
            ruta = PurePosixPath(
                info.filename.replace('\\', '/')
            )

            nombre = ruta.name

            # Ignoramos archivos ocultos y metadatos de macOS.
            if (
                not nombre
                or nombre.startswith('.')
                or '__MACOSX' in ruta.parts
            ):
                continue

            codigo, extension = os.path.splitext(nombre)

            if extension.lower() not in (
                '.jpg',
                '.jpeg',
                '.png',
                '.webp'
            ):
                continue

            if not codigo.strip():
                continue

            # ZIP cifrado: no aceptamos archivos protegidos.
            if info.flag_bits & 0x1:
                raise ImagenInvalida(
                    'El ZIP contiene archivos cifrados.'
                )

            # Evitamos relaciones de compresión anormales.
            if (
                info.compress_size > 0
                and info.file_size / info.compress_size > 1000
            ):
                raise ImagenInvalida(
                    'El ZIP contiene una entrada con compresión sospechosa.'
                )

            # No permitimos que una sola imagen ocupe más de 5 MB.
            if info.file_size > MAX_BYTES:
                data = b'x' * (MAX_BYTES + 1)

            else:
                with zf.open(info, 'r') as entrada:
                    data = entrada.read(MAX_BYTES + 1)

            total_leido += len(data)

            if total_leido > ZIP_MAX_TOTAL:
                raise ImagenInvalida(
                    'El contenido leído del ZIP supera el límite permitido.'
                )

            # El servicio agregar_foto valida el contenido real.
            yield codigo.strip(), data
