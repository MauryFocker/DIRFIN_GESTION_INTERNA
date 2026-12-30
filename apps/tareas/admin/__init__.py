from django.contrib import admin

from ..models import EjecucionTarea, HorarioTarea, MovimientoTarea, RevisionTarea, Tarea


class HorarioInline(admin.TabularInline):
    model = HorarioTarea
    extra = 2


@admin.register(Tarea)
class TareaAdmin(admin.ModelAdmin):
    list_display = ("titulo", "seccion", "prioridad", "hora_limite", "responsable_principal", "responsable_secundario", "activa")
    list_filter = ("seccion", "prioridad", "activa")
    search_fields = ("titulo", "descripcion")
    list_editable = ("activa",)
    inlines = [HorarioInline]

    def save_model(self, request, obj, form, change):
        if not change:
            obj.creada_por = request.user
        super().save_model(request, obj, form, change)


class MovimientoInline(admin.TabularInline):
    model = MovimientoTarea
    extra = 0
    can_delete = False
    fields = ("fecha", "estado_anterior", "estado_nuevo", "usuario", "observacion")
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False


class RevisionInline(admin.TabularInline):
    model = RevisionTarea
    extra = 0
    can_delete = False
    fields = ("hora", "realizada_en", "usuario")
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(EjecucionTarea)
class EjecucionTareaAdmin(admin.ModelAdmin):
    """Historial de monitoreo diario (solo lectura)."""
    list_display = ("fecha", "tarea", "estado", "responsable_principal", "responsable_secundario", "completada_en")
    list_filter = ("fecha", "estado", "tarea__seccion", "tarea")
    date_hierarchy = "fecha"
    search_fields = ("tarea__titulo",)
    inlines = [RevisionInline, MovimientoInline]
    readonly_fields = ("tarea", "fecha", "estado", "responsable_principal", "responsable_secundario", "completada_en", "actualizada_en")

    def has_add_permission(self, request):
        return False
