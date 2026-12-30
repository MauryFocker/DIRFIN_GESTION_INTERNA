from django.contrib import messages
from django.core.paginator import Paginator
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views.generic import DetailView, FormView, TemplateView, View

from django.db.models import Prefetch

from apps.parametros.models import EstadoTicket
from apps.tickets.models import Ticket

from ..forms import AnexarForm, AsignarForm, FiltroTicketsForm, ReabrirForm, TicketForm
from ..permisos import perfil, puede_administrar_tickets, puede_cierre, tickets_accesibles, tickets_permitidos
from .base import FrontendMixin


class BandejaView(FrontendMixin, TemplateView):
    template_name = "frontend/bandeja.html"
    nav = "bandeja"
    cierre = False  # True en la bandeja de Cierre Contable
    por_pagina = 15

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        user = self.request.user
        filtro = FiltroTicketsForm(self.request.GET or None, user=user, cierre=self.cierre)
        base = tickets_permitidos(user, self.cierre)
        qs = filtro.filtrar(base).select_related("categoria", "unidad", "entidad", "estado", "asignado_a", "seccion", "origen__seccion").prefetch_related(
            Prefetch("anexos", queryset=Ticket.objects.select_related("seccion")))
        # Chips con el conteo por estado (respetan los demás filtros salvo el de estado)
        sin_estado = filtro.filtrar(base.all()) if not self.request.GET.get("estado") else base
        conteo = {e: 0 for e in EstadoTicket.objects.all()}
        for e in conteo:
            conteo[e] = sin_estado.filter(estado=e).count()
        ctx.update(
            filtro=filtro,
            page=Paginator(qs, self.por_pagina).get_page(self.request.GET.get("page")),
            chips=[{"estado": e, "n": n} for e, n in conteo.items()],
            hay_filtros=any(v for k, v in self.request.GET.items() if k != "page"),
            cierre=self.cierre,
        )
        return ctx


class CierreMixin:
    """Solo contables (y superusuario). Los demás reciben 403 aunque tengan sección DAI."""
    requiere_seccion = False
    cierre = True

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not puede_cierre(request.user):
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)


class CierreBandejaView(CierreMixin, BandejaView):
    nav = "cierre_bandeja"


class TicketNuevoView(FrontendMixin, FormView):
    template_name = "frontend/ticket_form.html"
    form_class = TicketForm
    nav = "bandeja"
    cierre = False

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), "user": self.request.user, "cierre": self.cierre}

    def get_context_data(self, **kwargs):
        return super().get_context_data(cierre=self.cierre, **kwargs)

    def form_valid(self, form):
        self.ticket = form.save()
        messages.success(self.request, f"Ticket {self.ticket.codigo} creado correctamente.")
        return redirect(reverse("frontend:detalle", args=[self.ticket.pk]))


class CierreTicketNuevoView(CierreMixin, TicketNuevoView):
    nav = "cierre_bandeja"


class TicketDetalleView(FrontendMixin, DetailView):
    template_name = "frontend/ticket_detalle.html"
    context_object_name = "ticket"
    nav = "bandeja"
    requiere_seccion = False  # el alcance lo fija tickets_accesibles (DAI o Cierre Contable)

    def get_object(self, queryset=None):
        """Ticket propio, o de la misma cadena de anexos que uno propio (solo lectura: ver el trabajo de otras secciones)."""
        user = self.request.user
        t = get_object_or_404(Ticket.objects.select_related(
            "categoria", "unidad", "entidad", "estado", "asignado_a", "seccion", "modulo", "origen__seccion", "subcategoria"), pk=self.kwargs["pk"])
        accesibles = tickets_accesibles(user)
        t.propio = accesibles.filter(pk=t.pk).exists()
        t.familia_ = [x for x in t.familia() if x.pk != t.pk]
        if not t.propio and not accesibles.filter(pk__in=[x.pk for x in t.familia_]).exists():
            raise Http404
        return t

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["historial"] = self.object.historial.select_related("estado_anterior", "estado_nuevo", "asignado_a", "usuario")
        ctx["adjuntos"] = self.object.adjuntos.all()
        t, user = self.object, self.request.user
        terminado = t.estado.tipo_estado == EstadoTicket.TERMINADO
        admin = puede_administrar_tickets(user) and t.propio
        ctx["cierre"] = t.seccion.nombre.casefold() == "contabilidad" and puede_cierre(user)
        ctx["nav"] = "cierre_bandeja" if ctx["cierre"] else self.nav
        ctx.update(
            reaperturas=t.historial.filter(estado_nuevo__tipo_estado=EstadoTicket.REABIERTO).count(),
            puede_asignar=admin and not terminado,
            puede_reabrir=admin and terminado,
            puede_anexar=puede_anexar(user, t) and not terminado,
            familia=t.familia_,
        )
        if admin:
            ctx["form_asignar"] = AsignarForm(ticket=t, user=user)
            ctx["form_reabrir"] = ReabrirForm(ticket=t, user=user)
        if ctx["puede_anexar"]:
            ctx["form_anexar"] = AnexarForm(ticket=t, user=user)
        return ctx


class _AccionTicketView(FrontendMixin, View):
    """POST de administrador de departamento sobre un ticket de su alcance."""
    form_class = None
    ok = ""
    nav = "bandeja"
    requiere_seccion = False

    @staticmethod
    def permitido(user, ticket):
        return puede_administrar_tickets(user)

    def post(self, request, pk):
        ticket = get_object_or_404(tickets_accesibles(request.user).select_related("estado", "seccion"), pk=pk)
        if not self.permitido(request.user, ticket):
            raise PermissionDenied
        form = self.form_class(request.POST, ticket=ticket, user=request.user)
        if form.is_valid():
            res = form.save()
            messages.success(request, self.ok.format(pk=ticket.pk, codigo=ticket.codigo, anexo=res.codigo))
        else:
            for errores in form.errors.values():
                for e in errores:
                    messages.error(request, e)
        return redirect("frontend:detalle", pk=ticket.pk)


class TicketAsignarView(_AccionTicketView):
    form_class = AsignarForm
    ok = "Ticket {codigo} asignado correctamente."


class TicketReabrirView(_AccionTicketView):
    form_class = ReabrirForm
    ok = "Ticket {codigo} reingresado."


def puede_anexar(user, ticket):
    """Administrador del departamento o el especialista asignado, sobre un ticket propio."""
    p = perfil(user)
    return ticket.propio and (puede_administrar_tickets(user) or (p is not None and ticket.asignado_a_id == p.pk))


class TicketAnexarView(_AccionTicketView):
    form_class = AnexarForm
    ok = "Ticket {codigo} anexado: se creó {anexo} en la otra sección."

    @staticmethod
    def permitido(user, ticket):
        ticket.propio = True  # la consulta ya está acotada a tickets propios
        return puede_anexar(user, ticket)
