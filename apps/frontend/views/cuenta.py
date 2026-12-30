from django.contrib import messages
from django.contrib.auth.views import PasswordChangeView
from django.urls import reverse_lazy
from django.views.generic import TemplateView

from apps.trabajadores.models import RegistroAcceso

from ..forms_cuenta import CambiarPasswordForm
from .base import FrontendMixin


class CuentaView(FrontendMixin, TemplateView):
    template_name = "frontend/cuenta.html"
    nav = "cuenta"
    requiere_seccion = False

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["accesos"] = RegistroAcceso.objects.filter(usuario=self.request.user).exclude(evento=RegistroAcceso.LOGIN_FALLIDO)[:20]
        return ctx


class CambiarPasswordView(FrontendMixin, PasswordChangeView):
    template_name = "frontend/password.html"
    form_class = CambiarPasswordForm
    success_url = reverse_lazy("frontend:cuenta")
    nav = "cuenta"
    requiere_seccion = False

    def form_valid(self, form):
        self.request.user._request = self.request  # para registrar IP y navegador en la bitácora
        messages.success(self.request, "Tu contraseña fue actualizada correctamente.")
        return super().form_valid(form)
