from django.contrib import admin

from .models import ArchivoInf, ReglaArchivo, VersionArchivo


class VersionInline(admin.TabularInline):
    model = VersionArchivo
    extra = 0
    can_delete = False
    fields = readonly_fields = ("numero", "nota", "usuario", "fecha", "contenido")

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(ArchivoInf)
class ArchivoInfAdmin(admin.ModelAdmin):
    list_display = ("nombre", "unidad_informante", "tipo", "formato", "creado_por", "creado_en")
    list_filter = ("unidad_informante", "tipo", "formato")
    search_fields = ("nombre",)
    inlines = [VersionInline]


@admin.register(ReglaArchivo)
class ReglaArchivoAdmin(admin.ModelAdmin):
    list_display = ("tipo", "etiqueta", "activa")
    list_filter = ("tipo", "activa")
