from types import SimpleNamespace

from django import forms
from django.contrib import admin
from django.core.exceptions import ValidationError

from apps.parametros.models import Seccion

from ..models import RegistroAcceso, Trabajador
from ..validators import NueveDigitosValidator


class TrabajadorForm(forms.ModelForm):
    password = forms.CharField(
        label="Contraseña", required=False, widget=forms.PasswordInput(render_value=False, attrs={"autocomplete": "new-password", "maxlength": 9}),
        help_text="9 caracteres: dígitos, el último puede ser K. Obligatoria al crear; al editar, déjala en blanco para no cambiarla.",
    )

    class Meta:
        model = Trabajador
        fields = ["rut", "grado", "nombre", "seccion", "secciones_adicionales", "rol", "puede_crear_tareas", "es_admin_depto", "activo"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["rut"].required = True

    def clean_rut(self):
        return (self.cleaned_data["rut"] or "").strip().upper()

    def clean_password(self):
        return self.cleaned_data["password"].upper()

    def clean(self):
        datos = super().clean()
        if datos.get("rol") == Trabajador.CONTABLE:
            ids = {datos["seccion"].pk if datos.get("seccion") else None, *[s.pk for s in datos.get("secciones_adicionales", [])]}
            if not Seccion.objects.filter(nombre__iexact="Contabilidad", pk__in=ids).exists():
                self.add_error("rol", "El rol Contable requiere la sección Contabilidad (principal o adicional).")
        password, rut = datos.get("password"), datos.get("rut")
        if not self.instance.pk and not password:
            self.add_error("password", "Debes definir una contraseña para el nuevo trabajador.")
        if self.instance.pk and not self.instance.usuario_id and not password:
            self.add_error("password", "Este trabajador aún no tiene acceso: define su contraseña.")
        if password:
            try:
                NueveDigitosValidator().validate(password, user=SimpleNamespace(get_username=lambda: rut or ""))
            except ValidationError as e:
                self.add_error("password", e)
        return datos


@admin.register(Trabajador)
class TrabajadorAdmin(admin.ModelAdmin):
    form = TrabajadorForm
    list_display = ("rut", "grado", "nombre", "seccion", "rol", "puede_crear_tareas", "es_admin_depto", "activo")
    list_filter = ("seccion", "rol", "activo")
    filter_horizontal = ("secciones_adicionales",)
    search_fields = ("rut", "nombre", "grado")
    fieldsets = (
        ("Identificación", {"fields": ("rut", "grado", "nombre")}),
        ("Acceso al sistema", {"fields": ("password", "rol", "puede_crear_tareas", "es_admin_depto", "activo")}),
        ("Departamento", {"fields": ("seccion", "secciones_adicionales")}),
    )

    def save_model(self, request, obj, form, change):
        obj._password = form.cleaned_data.get("password")
        super().save_model(request, obj, form, change)


@admin.register(RegistroAcceso)
class RegistroAccesoAdmin(admin.ModelAdmin):
    """Bitácora de solo lectura: ingresos, salidas y cambios de contraseña."""
    list_display = ("fecha", "evento", "rut_ingresado", "usuario", "ip")
    list_filter = ("evento", "fecha")
    search_fields = ("rut_ingresado", "usuario__username", "ip")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
