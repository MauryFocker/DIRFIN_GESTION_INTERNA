from django.contrib import admin
from django.utils.html import format_html

from ..models import AdjuntoTicket, HistorialTicket, Ticket


class AdjuntoInline(admin.TabularInline):
    model = AdjuntoTicket
    extra = 1
    fields = ("archivo", "descripcion", "subido_por", "subido_en")
    readonly_fields = ("subido_por", "subido_en")


class HistorialInline(admin.TabularInline):
    model = HistorialTicket
    extra = 0
    can_delete = False
    fields = ("fecha", "estado_anterior", "estado_nuevo", "asignado_a", "usuario", "observacion")
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    list_display = ("codigo", "categoria", "unidad", "entidad", "muestra_estado", "prioridad", "asignado_a", "creado_en")
    list_filter = ("seccion", "estado", "prioridad", "creado_en", "unidad", "entidad", "asignado_a")
    search_fields = ("id", "solicitante", "grado_solicitante__abreviacion", "descripcion", "nombre_programa", "observacion")
    # Sin date_hierarchy: en MySQL/Windows sin tablas de zona horaria falla; el filtro por fecha usa rangos y sí funciona.
    readonly_fields = ("seccion", "numero", "origen", "creado_en", "actualizado_en")
    inlines = [AdjuntoInline, HistorialInline]
    list_select_related = ("categoria", "unidad", "entidad", "estado", "asignado_a")

    @admin.display(description="Estado", ordering="estado__orden")
    def muestra_estado(self, obj):
        return format_html(
            '<span style="background:{};color:#fff;padding:2px 8px;border-radius:10px">{}</span>',
            obj.estado.color_estado, obj.estado,
        )

    def save_model(self, request, obj, form, change):
        obj._usuario = request.user
        super().save_model(request, obj, form, change)

    def save_formset(self, request, form, formset, change):
        instancias = formset.save(commit=False)
        for inst in instancias:
            if isinstance(inst, AdjuntoTicket) and not inst.subido_por_id:
                inst.subido_por = request.user
            inst.save()
        formset.save_m2m()
        for obj in formset.deleted_objects:
            obj.delete()
