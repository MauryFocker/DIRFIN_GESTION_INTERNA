import os
import re
from datetime import date

from django import forms
from django.contrib import messages
from django.core.files.base import ContentFile
from django.db.models import Count, Max, OuterRef, Subquery
from django.http import FileResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View
from django.views.generic import TemplateView

from apps.archivos import lector
from apps.archivos.models import FORMATOS, ArchivoInf, ReglaArchivo, VersionArchivo

from .base import FrontendMixin
from .tickets import CierreMixin  # mismo acceso que Cierre Contable (Contabilidad y superusuario)

MAX_MB = 20


class SubirForm(forms.Form):
    unidad_informante = forms.ChoiceField(choices=[("", "Seleccione la unidad…")] + ArchivoInf.UNIDADES, label="Unidad que informa", widget=forms.Select(attrs={"class": "form-select"}))
    tipo = forms.ChoiceField(choices=[("", "Seleccione el tipo…")] + ArchivoInf.TIPOS, label="Tipo de archivo", widget=forms.Select(attrs={"class": "form-select"}))
    archivo = forms.FileField(label="Archivo (XML, CSV o XLSX)", widget=forms.ClearableFileInput(attrs={"class": "form-control", "accept": ".xml,.csv,.xlsx"}))

    def clean_archivo(self):
        f = self.cleaned_data["archivo"]
        if os.path.splitext(f.name)[1].lower().lstrip(".") not in FORMATOS:
            raise forms.ValidationError("Solo se aceptan archivos XML, CSV o XLSX.")
        if f.size > MAX_MB * 1024 * 1024:
            raise forms.ValidationError(f"El archivo supera {MAX_MB} MB.")
        return f


def reglas_de(tipo):
    return {r.etiqueta: set(r.valores) for r in ReglaArchivo.objects.filter(tipo=tipo, activa=True)}


def archivos_subidos():
    ultima = VersionArchivo.objects.filter(archivo=OuterRef("pk")).order_by("-numero")
    return ArchivoInf.objects.annotate(ultima_pk=Subquery(ultima.values("pk")[:1]), ultima_n=Subquery(ultima.values("numero")[:1]), ultima_etq=Subquery(ultima.values("etiqueta")[:1]))


def nueva_version(archivo, data, nota, user, etiqueta=""):
    n = (archivo.versiones.aggregate(m=Max("numero"))["m"] or 0) + 1
    v = VersionArchivo(archivo=archivo, numero=n, nota=nota, usuario=user, etiqueta=etiqueta.strip()[:15])
    v.contenido.save(archivo.nombre, ContentFile(data), save=False)
    v.save()
    return v


def _version(pk):
    return get_object_or_404(VersionArchivo.objects.select_related("archivo"), pk=pk)


class _Vista(CierreMixin, FrontendMixin):
    pass


class AnalizadorView(_Vista, TemplateView):
    template_name = "frontend/archivos_analizador.html"
    nav = "archivos_analizador"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        g = self.request.GET
        ctx["form"] = kwargs.get("form") or SubirForm()
        v = VersionArchivo.objects.select_related("archivo").filter(pk=g.get("v") or 0).first()
        tipo = v.archivo.tipo if v else (g.get("tipo") if g.get("tipo") in dict(ArchivoInf.TIPOS) else ArchivoInf.COMPROMISOS)
        reglas = reglas_de(tipo)
        revisado = bool(v) and g.get("revisar") == "1"  # el análisis solo corre cuando se pide
        if v:
            q, solo = g.get("q", "").strip(), revisado and g.get("todo") != "1"  # tras revisar se muestran primero solo los registros con error
            with v.contenido.open("rb") as f:
                lectura = lector.leer(f.read(), v.archivo.formato, reglas if revisado else {}, q, solo)
            ctx.update(version=v, lectura=lectura, q=q, solo=solo and bool(lectura["hallazgos"]), revisado=revisado, n_reglas=len(reglas),
                       es_ultima=v.numero == v.archivo.actual.numero)
        else:
            ctx["archivos"] = archivos_subidos().select_related("creado_por")[:100]
        ctx.update(
            tipo_reglas=tipo, reglas=ReglaArchivo.objects.filter(tipo=tipo), tipos=ArchivoInf.TIPOS, hay_reglas=bool(reglas),
            selector=archivos_subidos()[:200])
        sin_revisar = g.copy()
        sin_revisar.pop("revisar", None)  # guardar una regla no debe disparar la revisión
        ctx["next"] = self.request.path + (f"?{sin_revisar.urlencode()}" if sin_revisar else "")
        return ctx

    def post(self, request):
        form = SubirForm(request.POST, request.FILES)
        if not form.is_valid():
            return self.render_to_response(self.get_context_data(form=form))
        f = form.cleaned_data["archivo"]
        archivo = ArchivoInf.objects.create(
            unidad_informante=form.cleaned_data["unidad_informante"], tipo=form.cleaned_data["tipo"], nombre=os.path.basename(f.name)[:200],
            formato=os.path.splitext(f.name)[1].lower().lstrip("."), creado_por=request.user)
        v = nueva_version(archivo, f.read(), "Archivo original subido.", request.user)
        messages.success(request, f"Archivo «{archivo.nombre}» subido como versión 1.")
        return redirect(f"{request.path}?v={v.pk}")


def _volver(request, defecto):
    nxt = request.POST.get("next", "")
    return redirect(nxt if url_has_allowed_host_and_scheme(nxt, request.get_host()) else defecto)


class CorregirView(_Vista, View):
    """Reemplaza de una vez los valores incorrectos detectados y guarda UNA versión nueva."""

    def post(self, request, pk):
        v = _version(pk)
        p = request.POST
        claves = sorted({x[6:] for x in p if re.fullmatch(r"nuevo_\d+", x)})
        grupos = {(p[f"etq_{k}"], p[f"val_{k}"]): p[f"nuevo_{k}"].strip() for k in claves if p[f"nuevo_{k}"].strip() and f"etq_{k}" in p}
        individuales = {int(x[3:]): p[x].strip() for x in p if re.fullmatch(r"ed_\d+", x) and p[x].strip()}
        destino = f"{reverse('frontend:archivos')}?v={v.pk}"
        if v.archivo.formato != "xml" or not (grupos or individuales):
            messages.error(request, "Escribe el valor correcto de al menos un grupo (la corrección masiva es solo para XML).")
            return redirect(destino)
        try:
            with v.contenido.open("rb") as f:
                data, resumen, total = lector.reemplazar_xml(f.read(), grupos, individuales)
        except lector.ET.ParseError as e:
            messages.error(request, f"No se pudo corregir: {e}")
            return redirect(destino)
        if not total:
            messages.warning(request, "No se encontró ningún valor para reemplazar.")
            return redirect(destino)
        nuevo = nueva_version(v.archivo, data, f"Corrección de {total} valor{'es' if total != 1 else ''}: " + "; ".join(resumen), request.user, p.get("etiqueta", ""))
        messages.success(request, f"{total} valores corregidos. Guardado como versión «{nuevo.rotulo}».")
        return redirect(f"{reverse('frontend:archivos')}?v={nuevo.pk}")


class AgregarReglaView(_Vista, View):
    def post(self, request):
        tipo, etq = request.POST.get("tipo", ""), request.POST.get("etiqueta", "").strip()
        valores = list(dict.fromkeys(x for x in re.split(r"[,;\s]+", request.POST.get("valores", "")) if x))
        if tipo not in dict(ArchivoInf.TIPOS) or not etq or not valores:
            messages.error(request, "Indica la etiqueta y al menos un valor incorrecto.")
        else:
            regla, _ = ReglaArchivo.objects.get_or_create(tipo=tipo, etiqueta=etq)
            regla.valores_incorrectos = "\n".join(dict.fromkeys([*regla.valores, *valores]))
            regla.activa = True
            regla.save()
            messages.success(request, f"Regla guardada: {etq} no debe valer {', '.join(valores)}.")
        return _volver(request, reverse("frontend:archivos"))


class EliminarReglaView(_Vista, View):
    def post(self, request, pk):
        get_object_or_404(ReglaArchivo, pk=pk).delete()
        messages.success(request, "Regla eliminada.")
        return _volver(request, reverse("frontend:archivos"))


class RenombrarView(_Vista, View):
    """Cambia el nombre del archivo (afecta a todas sus versiones; conserva la extensión)."""

    def post(self, request, pk):
        a = get_object_or_404(ArchivoInf, pk=pk)
        nombre = re.sub(r"[\\/:*?\"<>|]", "", request.POST.get("nombre", "")).strip()[:195]
        if not nombre:
            messages.error(request, "Escribe el nuevo nombre del archivo.")
        else:
            if not nombre.lower().endswith(f".{a.formato}"):
                nombre += f".{a.formato}"
            a.nombre = nombre
            a.save(update_fields=["nombre"])
            messages.success(request, f"Archivo renombrado a «{nombre}».")
        return redirect(f"{reverse('frontend:archivos')}?v={request.POST.get('v') or a.actual.pk}")


class ReemplazarView(_Vista, View):
    """Sube el archivo completo definitivo: queda como versión nueva del mismo archivo (el historial no se pierde)."""

    def post(self, request, pk):
        a = get_object_or_404(ArchivoInf, pk=pk)
        f = request.FILES.get("archivo")
        destino = f"{reverse('frontend:archivos')}?v={a.actual.pk}"
        if not f or os.path.splitext(f.name)[1].lower().lstrip(".") != a.formato:
            messages.error(request, f"Selecciona un archivo {a.formato.upper()} (el mismo formato del archivo base).")
        elif f.size > MAX_MB * 1024 * 1024:
            messages.error(request, f"El archivo supera {MAX_MB} MB.")
        else:
            nuevo = nueva_version(a, f.read(), f"Archivo base reemplazado por «{os.path.basename(f.name)[:150]}».", request.user, request.POST.get("etiqueta", ""))
            messages.success(request, f"Archivo base reemplazado. Guardado como versión «{nuevo.rotulo}».")
            destino = f"{reverse('frontend:archivos')}?v={nuevo.pk}"
        return redirect(destino)


class RestaurarView(_Vista, View):
    """Volver atrás sin perder nada: la versión elegida se copia como versión nueva."""

    def post(self, request, pk):
        v = _version(pk)
        with v.contenido.open("rb") as f:
            nuevo = nueva_version(v.archivo, f.read(), f"Restaurada desde {v.rotulo}.", request.user)
        messages.success(request, f"Versión «{v.rotulo}» restaurada como «{nuevo.rotulo}».")
        return redirect("frontend:archivo_detalle", pk=v.archivo_id)


class DescargarView(_Vista, View):
    def get(self, request, pk):
        v = _version(pk)
        return FileResponse(v.contenido.open("rb"), as_attachment=True, filename=v.nombre_descarga)


class HistorialView(_Vista, TemplateView):
    template_name = "frontend/archivos_historial.html"
    nav = "archivos_historial"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        unidad, tipo = self.request.GET.get("unidad", ""), self.request.GET.get("tipo", "")
        todos = ArchivoInf.objects.all()
        archivos = todos.annotate(n_versiones=Count("versiones"), ultima=Max("versiones__fecha")).select_related("creado_por")
        if unidad in dict(ArchivoInf.UNIDADES):
            archivos = archivos.filter(unidad_informante=unidad)
        else:
            unidad = ""
        cuenta_t = dict(archivos.values_list("tipo").annotate(n=Count("id")))
        if tipo in dict(ArchivoInf.TIPOS):
            archivos = archivos.filter(tipo=tipo)
        else:
            tipo = ""
        # Agrupado por mes de carga (en Python: TruncMonth/date_hierarchy fallan en MySQL sin tablas de zona horaria)
        meses = {}
        for a in archivos.order_by("-creado_en"):
            f = timezone.localtime(a.creado_en)
            meses.setdefault((f.year, f.month), []).append(a)
        cuenta_u = dict(todos.values_list("unidad_informante").annotate(n=Count("id")))
        ctx.update(
            unidad=unidad, tipo=tipo, total=sum(map(len, meses.values())), total_todos=sum(cuenta_u.values()),
            meses=[{"fecha": date(y, m, 1), "archivos": lst} for (y, m), lst in meses.items()],
            unidades=[{"clave": k, "nombre": n, "n": cuenta_u.get(k, 0)} for k, n in ArchivoInf.UNIDADES],
            chips=[{"tipo": t, "n": cuenta_t.get(t, 0)} for t, _ in ArchivoInf.TIPOS],
            nombre_unidad=dict(ArchivoInf.UNIDADES).get(unidad, ""))
        return ctx


class DetalleArchivoView(_Vista, TemplateView):
    template_name = "frontend/archivos_detalle.html"
    nav = "archivos_historial"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        a = get_object_or_404(ArchivoInf, pk=self.kwargs["pk"])
        ctx.update(archivo=a, versiones=a.versiones.select_related("usuario"))
        return ctx
