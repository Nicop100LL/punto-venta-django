# context_processors.py
from .models import TiendaConfig

def tienda_activa(request):
    u = request.user
    if not u.is_authenticated or not u.empresa_id or u.es_empleado:
        return {'tienda_activa': False}
    return {'tienda_activa': TiendaConfig.objects.filter(
        empresa_id=u.empresa_id, activa=True).exists()}