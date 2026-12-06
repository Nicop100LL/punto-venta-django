# decorators.py
from functools import wraps
from django.contrib.auth.decorators import login_required
from django.http import Http404
from .models import TiendaConfig

def tienda_requerida(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        u = request.user
        if not u.empresa_id or u.es_empleado:
            raise Http404
        cfg = TiendaConfig.objects.filter(empresa_id=u.empresa_id, activa=True).first()
        if cfg is None:
            raise Http404
        request.tienda_cfg = cfg
        return view(request, *args, **kwargs)
    return login_required(wrapper)