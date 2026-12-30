from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect, render

from ..permisos import es_global, perfil, puede_cierre, secciones_permitidas


class FrontendMixin(LoginRequiredMixin):
    """Exige login y que el usuario tenga una sección asignada (rol)."""
    nav = ""
    requiere_seccion = True

    def dispatch(self, request, *args, **kwargs):
        if self.requiere_seccion and request.user.is_authenticated and not secciones_permitidas(request.user).exists():
            if puede_cierre(request.user) and not request.user.is_superuser:
                return redirect("frontend:cierre_bandeja")
            return render(request, "frontend/sin_acceso.html", status=403)
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(nav=self.nav, es_global=es_global(self.request.user), perfil=perfil(self.request.user),
                   puede_cierre=puede_cierre(self.request.user), secciones_dai=secciones_permitidas(self.request.user).exists())
        return ctx
