from datetime import timedelta

from django import forms
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm
from django.utils import timezone

from apps.trabajadores.models import RegistroAcceso
from apps.trabajadores.validators import RUT_RE

MAX_INTENTOS = 5
VENTANA_BLOQUEO = timedelta(minutes=15)
NUM = {"maxlength": "9", "pattern": "[0-9]{8}[0-9kK]", "autocomplete": "off", "autocapitalize": "characters"}


class LoginForm(AuthenticationForm):
    """Ingreso con RUT y contraseña de 9 caracteres (dígitos; el último puede ser K). Bloquea tras varios intentos fallidos."""
    error_messages = {
        "invalid_login": "RUT o contraseña incorrectos.",
        "inactive": "Esta cuenta está desactivada. Contacta al administrador.",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = "RUT"
        self.fields["username"].widget.attrs.update({**NUM, "class": "form-control", "placeholder": "9 caracteres, sin puntos ni guion", "autofocus": True, "autocomplete": "username"})
        self.fields["password"].widget.attrs.update({**NUM, "class": "form-control", "placeholder": "9 caracteres", "autocomplete": "current-password"})

    def clean_username(self):
        rut = self.cleaned_data["username"].strip().upper()
        if not RUT_RE.match(rut):
            raise forms.ValidationError("El RUT debe tener 9 caracteres: dígitos, y el último puede ser K.")
        return rut

    def clean_password(self):
        return self.cleaned_data["password"].upper()  # la K da igual en mayúscula o minúscula

    def clean(self):
        rut = self.cleaned_data.get("username")
        if rut:
            desde = timezone.now() - VENTANA_BLOQUEO
            ultimo_ok = RegistroAcceso.objects.filter(rut_ingresado=rut, evento=RegistroAcceso.LOGIN, fecha__gte=desde).order_by("-fecha").first()
            fallos = RegistroAcceso.objects.filter(rut_ingresado=rut, evento=RegistroAcceso.LOGIN_FALLIDO, fecha__gte=desde)
            if ultimo_ok:
                fallos = fallos.filter(fecha__gt=ultimo_ok.fecha)
            if fallos.count() >= MAX_INTENTOS:
                raise forms.ValidationError("Demasiados intentos fallidos. Intenta nuevamente en 15 minutos.", code="bloqueado")
        return super().clean()


class CambiarPasswordForm(PasswordChangeForm):
    def clean_old_password(self):
        self.cleaned_data["old_password"] = self.cleaned_data["old_password"].upper()
        return super().clean_old_password()

    def clean_new_password1(self):
        return self.cleaned_data["new_password1"].upper()

    def clean_new_password2(self):
        return self.cleaned_data["new_password2"].upper()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        etiquetas = {"old_password": "Contraseña actual", "new_password1": "Nueva contraseña", "new_password2": "Repite la nueva contraseña"}
        for nombre, f in self.fields.items():
            f.label = etiquetas[nombre]
            f.widget.attrs.update({**NUM, "class": "form-control"})
        self.fields["old_password"].widget.attrs["autocomplete"] = "current-password"
        self.fields["new_password1"].widget.attrs["autocomplete"] = "new-password"
        self.fields["new_password2"].widget.attrs["autocomplete"] = "new-password"
