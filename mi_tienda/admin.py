from django.contrib import admin
from .models import TiendaConfig

@admin.register(TiendaConfig)
class TiendaConfigAdmin(admin.ModelAdmin):
    list_display = ('nombre_tienda', 'dominio', 'empresa', 'activa')

    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser