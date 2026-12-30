import json
from datetime import date, timedelta

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.views import View
from django.views.generic import FormView, TemplateView

from apps.parametros.models import EstadoTarea, Seccion
from apps.tareas.models import EjecucionTarea, RevisionTarea, Tarea
from apps.tareas.services import asegurar_ejecuciones

from ..forms_tareas import FiltroHistorialForm, TareaForm
from ..permisos import es_global, puede_crear_tareas, puede_editar_tareas, secciones_permitidas
from .base import FrontendMixin


def _ejecuciones(user):
    return EjecucionTarea.objects.filter(tarea__seccion__in=secciones_permitidas(user))


def _fecha(valor, defecto):
    try:
        return date.fromisoformat(valor)
    except (TypeError, ValueError):
        return defecto


def _estado_rev(r, fecha, hoy, ahora):
    if r.realizada_en:
        return "hecha"
    if fecha < hoy:
        return "omitida"
    return "toca" if r.hora <= ahora else "futura"


class TableroView(FrontendMixin, TemplateView):
    template_name = "frontend/tablero.html"
    nav = "tablero"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        user, hoy = self.request.user, timezone.localdate()
        fecha = min(_fecha(self.request.GET.get("fecha"), hoy), hoy)  # no hay tablero del futuro
        if fecha == hoy:
            asegurar_ejecuciones(hoy)
        seccion = None
        if es_global(user) and self.request.GET.get("seccion", "").isdigit():
            seccion = secciones_permitidas(user).filter(pk=self.request.GET["seccion"]).first()
        qs = _ejecuciones(user).filter(fecha=fecha).select_related("tarea", "tarea__seccion", "estado", "responsable_principal", "responsable_secundario").prefetch_related("revisiones")
        if seccion:
            qs = qs.filter(tarea__seccion=seccion)
        tarjetas = list(qs)
        ahora = timezone.localtime().time()
        for t in tarjetas:
            t.revs = [{"pk": r.pk, "hora": r.hora, "estado": _estado_rev(r, fecha, hoy, ahora), "realizada_en": r.realizada_en}
                      for r in t.revisiones.all()]
            t.revs_hechas = sum(1 for r in t.revs if r["estado"] == "hecha")
        for t in tarjetas:  # vencida: hoy, con hora límite pasada y sin completar
            t.vencida = fecha == hoy and bool(t.tarea.hora_limite) and ahora > t.tarea.hora_limite and t.estado.tipo_estado != EstadoTarea.COMPLETADA
        columnas = [{"estado": e, "tarjetas": [t for t in tarjetas if t.estado_id == e.pk]} for e in EstadoTarea.objects.all()]
        hechas = sum(1 for t in tarjetas if t.estado.tipo_estado == EstadoTarea.COMPLETADA)
        ctx.update(
            columnas=columnas, fecha=fecha, hoy=hoy, editable=fecha == hoy, seccion_sel=seccion,
            anterior=fecha - timedelta(days=1), siguiente=fecha + timedelta(days=1) if fecha < hoy else None,
            total=len(tarjetas), hechas=hechas, pct=round(100 * hechas / len(tarjetas)) if tarjetas else 0,
            puede_crear=puede_crear_tareas(user), puede_editar=puede_editar_tareas(user), secciones=secciones_permitidas(user) if es_global(user) else [],
        )
        return ctx


class TareaNuevaView(FrontendMixin, FormView):
    template_name = "frontend/tarea_form.html"
    form_class = TareaForm
    nav = "tablero"

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not puede_crear_tareas(request.user):
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), "user": self.request.user}

    def form_valid(self, form):
        tarea = form.save()
        asegurar_ejecuciones()  # la tarjeta aparece hoy mismo
        messages.success(self.request, f"Tarea «{tarea.titulo}» creada. " + (f"Se asignará el día {tarea.dia_mes} de cada mes." if tarea.dia_mes else "Se repetirá todos los días."))
        return redirect("frontend:tablero")


class TareaEditarView(FrontendMixin, FormView):
    """Edita una tarea ya creada (título, horarios, responsables, activa…). Solo administradores."""
    template_name = "frontend/tarea_form.html"
    form_class = TareaForm
    nav = "tablero"

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not puede_editar_tareas(request.user):
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)

    def get_tarea(self):
        return get_object_or_404(Tarea.objects.filter(seccion__in=secciones_permitidas(self.request.user)), pk=self.kwargs["pk"])

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), "user": self.request.user, "instance": self.get_tarea()}

    def get_context_data(self, **kwargs):
        return super().get_context_data(editando=True, **kwargs)

    def form_valid(self, form):
        tarea = form.save()
        asegurar_ejecuciones()  # aplica horarios nuevos a la tarjeta de hoy
        messages.success(self.request, f"Tarea «{tarea.titulo}» actualizada. Los cambios rigen desde hoy.")
        return redirect("frontend:tablero")


class TareaEliminarView(TareaEditarView):
    """Confirma y elimina una tarea con todo su historial (tarjetas, revisiones y movimientos)."""
    template_name = "frontend/tarea_eliminar.html"

    def get_form_kwargs(self):
        return {}

    def get_form(self, form_class=None):
        return None

    def get_context_data(self, **kwargs):
        t = self.get_tarea()
        return {**FrontendMixin.get_context_data(self, **kwargs), "tarea": t, "n_dias": t.ejecuciones.count()}

    def post(self, request, *args, **kwargs):
        tarea = self.get_tarea()
        titulo = tarea.titulo
        tarea.delete()
        messages.success(request, f"Tarea «{titulo}» eliminada junto con su historial.")
        return redirect("frontend:tablero")


class MoverTareaView(FrontendMixin, View):
    """POST: mueve la tarjeta de HOY a otra columna. Responde JSON."""

    def post(self, request, pk):
        ej = get_object_or_404(_ejecuciones(request.user).select_related("tarea", "estado"), pk=pk)
        if ej.fecha != timezone.localdate():
            return JsonResponse({"error": "Solo se puede mover el tablero de hoy; los días anteriores son de solo lectura."}, status=409)
        try:
            datos = json.loads(request.body or "{}")
            estado = EstadoTarea.objects.get(pk=int(datos["estado"]))
        except (ValueError, KeyError, EstadoTarea.DoesNotExist):
            return JsonResponse({"error": "Estado inválido."}, status=400)
        obs = str(datos.get("observacion", ""))[:1000]
        if estado.tipo_estado == EstadoTarea.BLOQUEADA and not obs.strip():
            return JsonResponse({"error": "Indica el motivo del bloqueo."}, status=400)
        ej.mover(estado, request.user, obs)
        return JsonResponse({"ok": True, "estado": estado.pk})


class MarcarRevisionView(FrontendMixin, View):
    """POST: marca una revisión del día como realizada, con el momento exacto y quién la hizo."""

    def post(self, request, pk):
        rev = get_object_or_404(RevisionTarea.objects.filter(ejecucion__tarea__seccion__in=secciones_permitidas(request.user)).select_related("ejecucion"), pk=pk)
        ahora = timezone.localtime()
        if rev.ejecucion.fecha != ahora.date():
            return JsonResponse({"error": "Solo se pueden marcar revisiones de hoy."}, status=409)
        if rev.realizada_en is None:
            if rev.hora > ahora.time():
                return JsonResponse({"error": f"Aún no es la hora de esta revisión ({rev.hora:%H:%M})."}, status=409)
            rev.realizada_en, rev.usuario = ahora, request.user
            rev.save(update_fields=["realizada_en", "usuario"])
        return JsonResponse({"ok": True, "hora": timezone.localtime(rev.realizada_en).strftime("%H:%M"), "usuario": rev.usuario.get_username() if rev.usuario else ""})


class DetalleEjecucionView(FrontendMixin, View):
    """GET: datos y trazabilidad de una tarjeta (para el panel lateral)."""

    def get(self, request, pk):
        ej = get_object_or_404(_ejecuciones(request.user).select_related("tarea", "estado", "responsable_principal", "responsable_secundario"), pk=pk)
        movs = ej.movimientos.select_related("estado_anterior", "estado_nuevo", "usuario")
        return JsonResponse({
            "titulo": ej.tarea.titulo, "descripcion": ej.tarea.descripcion, "fecha": ej.fecha.strftime("%d-%m-%Y"),
            "estado": str(ej.estado), "color": ej.estado.color_estado,
            "principal": str(ej.responsable_principal or ""), "secundario": str(ej.responsable_secundario or ""),
            "revisiones": [{
                "hora": r.hora.strftime("%H:%M"), "usuario": r.usuario.get_username() if r.usuario else "",
                "realizada": timezone.localtime(r.realizada_en).strftime("%d-%m-%Y %H:%M:%S") if r.realizada_en else "",
            } for r in ej.revisiones.select_related("usuario")],
            "limite": ej.tarea.hora_limite.strftime("%H:%M") if ej.tarea.hora_limite else "",
            "movimientos": [{
                "fecha": timezone.localtime(m.fecha).strftime("%d-%m-%Y %H:%M"),
                "de": str(m.estado_anterior) if m.estado_anterior else "", "a": str(m.estado_nuevo),
                "usuario": m.usuario.get_username() if m.usuario else "", "observacion": m.observacion,
            } for m in movs],
        })


class HistorialTareasView(FrontendMixin, TemplateView):
    template_name = "frontend/tareas_historial.html"
    nav = "tareas_historial"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        filtro = FiltroHistorialForm(self.request.GET or None, user=self.request.user)
        qs = _ejecuciones(self.request.user)
        if filtro.is_valid():
            d = filtro.cleaned_data
            if d["desde"]:
                qs = qs.filter(fecha__gte=d["desde"])
            if d["hasta"]:
                qs = qs.filter(fecha__lte=d["hasta"])
            if d["tarea"]:
                qs = qs.filter(tarea=d["tarea"])
        dias = (qs.values("fecha").annotate(
            total=Count("id"), hechas=Count("id", filter=Q(estado__tipo_estado=EstadoTarea.COMPLETADA)),
            bloqueadas=Count("id", filter=Q(estado__tipo_estado=EstadoTarea.BLOQUEADA))).order_by("-fecha"))
        pagina = Paginator(dias, 31).get_page(self.request.GET.get("page"))
        for d in pagina:
            d["pct"] = round(100 * d["hechas"] / d["total"]) if d["total"] else 0
        ctx.update(filtro=filtro, page=pagina)
        return ctx
