from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.paginator import Paginator
from django.http import JsonResponse
from django.shortcuts import render
from django.views.generic import TemplateView, View

from apps.tickets.models import Notificacion

from .base import FrontendMixin

EN_PANEL = 10


class _Propias(LoginRequiredMixin):
    def propias(self):
        return Notificacion.objects.filter(usuario=self.request.user)


class ContadorView(_Propias, View):
    def get(self, request):
        return JsonResponse({"no_leidas": self.propias().filter(leida=False).count()})


class PanelView(_Propias, View):
    """Fragmento HTML con las últimas 10 notificaciones (para el panel lateral)."""
    def get(self, request):
        items = self.propias().select_related("ticket__estado")[:EN_PANEL]
        return render(request, "frontend/_notif_panel.html", {"items": items})


class LeerView(_Propias, View):
    def post(self, request):
        self.propias().filter(leida=False).update(leida=True)
        return JsonResponse({"no_leidas": 0})


class HistorialNotificacionesView(FrontendMixin, _Propias, TemplateView):
    template_name = "frontend/notificaciones.html"
    nav = "notificaciones"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["page"] = Paginator(self.propias().select_related("ticket"), 25).get_page(self.request.GET.get("page"))
        return ctx
