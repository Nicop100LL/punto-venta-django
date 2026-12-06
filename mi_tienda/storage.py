from django.conf import settings
from django.core.files.storage import FileSystemStorage

def tienda_storage():
    return FileSystemStorage(location=settings.TIENDA_MEDIA_ROOT)