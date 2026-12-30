from django.contrib import admin
from django.utils.html import format_html

from ..models import CategoriaTicket, Entidad, EstadoTarea, Grado, EstadoTicket, Modulo, Seccion, SubCategoria, Unidad


@admin.register(Seccion)
class SeccionAdmin(admin.ModelAdmin):
    list_display = ("nombre", "codigo", "activa")
    list_filter = ("activa",)
    search_fields = ("nombre",)


@admin.register(Unidad)
class UnidadAdmin(admin.ModelAdmin):
    list_display = ("no_cia", "nombre_cia", "activa")
    list_filter = ("activa",)
    search_fields = ("no_cia", "nombre_cia")


@admin.register(Entidad)
class EntidadAdmin(admin.ModelAdmin):
    list_display = ("no_entidad", "nombre_entidad", "activa")
    list_filter = ("activa",)
    search_fields = ("no_entidad", "nombre_entidad")


@admin.register(EstadoTicket)
class EstadoTicketAdmin(admin.ModelAdmin):
    list_display = ("tipo_estado", "muestra_color", "color_estado", "orden", "fecha_actualiza")
    list_editable = ("orden",)
    readonly_fields = ("fecha_actualiza",)

    @admin.display(description="Color")
    def muestra_color(self, obj):
        return format_html(
            '<span style="display:inline-block;width:3em;height:1em;background:{};border-radius:3px"></span>',
            obj.color_estado,
        )


@admin.register(Modulo)
class ModuloAdmin(admin.ModelAdmin):
    list_display = ("nombre", "activo")
    list_filter = ("activo",)
    search_fields = ("nombre",)


@admin.register(CategoriaTicket)
class CategoriaTicketAdmin(admin.ModelAdmin):
    list_display = ("nombre", "seccion", "dato_extra", "activa")
    list_filter = ("seccion", "dato_extra", "activa")
    search_fields = ("nombre",)


@admin.register(SubCategoria)
class SubCategoriaAdmin(admin.ModelAdmin):
    list_display = ("nombre", "seccion", "activa")
    list_filter = ("seccion", "activa")
    search_fields = ("nombre",)


@admin.register(EstadoTarea)
class EstadoTareaAdmin(admin.ModelAdmin):
    list_display = ("tipo_estado", "muestra_color", "color_estado", "orden")
    list_editable = ("orden",)

    @admin.display(description="Color")
    def muestra_color(self, obj):
        return format_html(
            '<span style="display:inline-block;width:3em;height:1em;background:{};border-radius:3px"></span>', obj.color_estado)


@admin.register(Grado)
class GradoAdmin(admin.ModelAdmin):
    list_display = ("abreviacion", "nombre", "activo")
    list_filter = ("activo",)
