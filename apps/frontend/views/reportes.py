import io

from django.http import FileResponse, HttpResponseBadRequest
from django.views import View
from django.views.generic import TemplateView

from .. import periodos
from ..forms import ReporteForm
from ..informes import generar_pdf
from ..permisos import tickets_permitidos
from .base import FrontendMixin


class ReportesView(FrontendMixin, TemplateView):
    template_name = "frontend/reportes.html"
    nav = "reportes"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["form"] = ReporteForm(user=self.request.user)
        return ctx


class ReportePDFView(FrontendMixin, View):
    def get(self, request):
        form = ReporteForm(request.GET, user=request.user)
        if not form.is_valid():
            return HttpResponseBadRequest("Parámetros de reporte inválidos: " + "; ".join(f"{k}: {v[0]}" for k, v in form.errors.items()))
        d = form.cleaned_data
        buf = io.BytesIO()
        generar_pdf(
            buf, usuario=request.user, qs_base=tickets_permitidos(request.user),
            secciones=form.secciones_elegidas(), tipo=d["tipo"], referencia=d["referencia"], incluir=d["incluir"],
        )
        buf.seek(0)
        nombre = f"reporte_{d['tipo']}_{periodos.rango(d['tipo'], d['referencia'])[0]:%Y%m%d}.pdf"
        return FileResponse(buf, content_type="application/pdf", filename=nombre)
