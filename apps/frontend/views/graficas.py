from django.views.generic import TemplateView

from ..estadisticas import PALETA, resumen
from ..forms import FiltroGraficasForm
from ..permisos import tickets_permitidos
from .base import FrontendMixin
from .tickets import CierreMixin


class GraficasView(FrontendMixin, TemplateView):
    template_name = "frontend/graficas.html"
    nav = "graficas"
    cierre = False

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        filtro = FiltroGraficasForm(self.request.GET or None, user=self.request.user, cierre=self.cierre)
        desde, hasta = filtro.rango()
        datos = resumen(filtro.filtrar(tickets_permitidos(self.request.user, self.cierre)), desde, hasta)
        ctx.update(cierre=self.cierre, filtro=filtro, datos=datos, datos_json={**datos, "paleta": PALETA}, desde=desde, hasta=hasta)
        return ctx


class CierreGraficasView(CierreMixin, GraficasView):
    nav = "cierre_graficas"
