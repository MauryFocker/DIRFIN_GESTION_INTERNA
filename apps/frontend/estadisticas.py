"""Agregaciones de tickets compartidas por las gráficas y los reportes PDF.

La agrupación por día/mes se hace en Python (no en SQL) porque MySQL en
Windows no trae las tablas de zonas horarias que Django necesita para
agrupar en America/Santiago.
"""
from collections import Counter
from datetime import date, timedelta

from django.db.models import Count
from django.utils import timezone

from apps.parametros.models import EstadoTicket
from apps.tickets.models import HistorialTicket

from .periodos import MESES, a_datetime

PALETA = ["#0057B8", "#001489", "#041E42", "#5B9BD5", "#7A8CC2", "#2E7BD6", "#9FB4D9", "#3A4F7A", "#CCCCCC", "#6C8EBF"]


def _corto(texto, n=42):
    return texto if len(texto) <= n else texto[: n - 1] + "…"


def formato_duracion(delta):
    if delta is None:
        return "—"
    horas = int(delta.total_seconds() // 3600)
    d, h = divmod(horas, 24)
    return f"{d} d {h} h" if d else f"{h} h"


def serie_temporal(creados, terminados, desde, hasta):
    """creados/terminados: listas de datetimes. desde/hasta: date (hasta exclusivo).
    Agrupa por día si el rango es <= 31 días, si no por mes."""
    por_dia = (hasta - desde).days <= 31
    etiquetas, claves = [], []
    if por_dia:
        d = desde
        while d < hasta:
            claves.append((d.year, d.month, d.day))
            etiquetas.append(d.strftime("%d-%m"))
            d += timedelta(days=1)
    else:
        y, m = desde.year, desde.month
        while date(y, m, 1) < hasta:
            claves.append((y, m))
            etiquetas.append(f"{MESES[m - 1][:3].capitalize()} {str(y)[2:]}")
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)

    def clave(dt):
        l = timezone.localtime(dt)
        return (l.year, l.month, l.day) if por_dia else (l.year, l.month)

    c, t = Counter(clave(x) for x in creados), Counter(clave(x) for x in terminados)
    return {
        "etiquetas": etiquetas,
        "creados": [c.get(k, 0) for k in claves],
        "terminados": [t.get(k, 0) for k in claves],
    }


def resumen(qs, desde, hasta):
    """Estadísticas de un queryset de tickets. desde/hasta: date (hasta exclusivo)."""
    qs = qs.order_by()
    filas = list(qs.values_list("id", "creado_en", "estado__tipo_estado"))
    ids_term = [i for i, _, e in filas if e == EstadoTicket.TERMINADO]
    fecha_term = {}
    if ids_term:
        for h in HistorialTicket.objects.filter(ticket_id__in=ids_term, estado_nuevo__tipo_estado=EstadoTicket.TERMINADO).order_by("fecha"):
            fecha_term[h.ticket_id] = h.fecha  # la última vez que pasó a terminado
    creado = {i: c for i, c, _ in filas}
    duraciones = [fecha_term[i] - creado[i] for i in ids_term if i in fecha_term]
    promedio = sum(duraciones, timedelta()) / len(duraciones) if duraciones else None

    reab = Counter(HistorialTicket.objects.filter(
        ticket__in=qs.values("pk"), estado_nuevo__tipo_estado=EstadoTicket.REABIERTO).values_list("ticket_id", flat=True))
    total = len(filas)
    estados = list(EstadoTicket.objects.all())
    cuenta = dict(qs.values_list("estado__tipo_estado").annotate(n=Count("id")))
    por_estado = [
        {"estado": e.get_tipo_estado_display(), "n": cuenta.get(e.tipo_estado, 0), "color": e.color_estado} for e in estados
    ]

    def agrupar(campos, etiqueta, limite=None, sin="Sin asignar"):
        filas_ = qs.values(*campos).annotate(n=Count("id")).order_by("-n", *campos)
        out = [{"etiqueta": etiqueta(f) if f[campos[0]] is not None else sin, "n": f["n"]} for f in filas_]
        return out[:limite] if limite else out

    return {
        "total": total,
        "terminados": len(ids_term),
        "abiertos": total - len(ids_term),
        "reabiertos": len(reab),  # tickets distintos reabiertos al menos una vez
        "reaperturas": sum(reab.values()),  # total de reaperturas
        "pct_terminados": round(100 * len(ids_term) / total) if total else 0,
        "promedio": formato_duracion(promedio),
        "por_estado": por_estado,
        "por_categoria": agrupar(["categoria__nombre"], lambda f: _corto(f["categoria__nombre"]), 12),
        "por_subcategoria": agrupar(["subcategoria__nombre"], lambda f: f["subcategoria__nombre"], 12, sin="Sin sub-categoría"),
        "por_modulo": agrupar(["modulo__nombre"], lambda f: _corto(f["modulo__nombre"]), 12, sin="Sin módulo"),
        "por_unidad": agrupar(["unidad__no_cia", "unidad__nombre_cia"], lambda f: f"{f['unidad__no_cia']} {_corto(f['unidad__nombre_cia'], 28)}", 10),
        "por_entidad": agrupar(["entidad__no_entidad", "entidad__nombre_entidad"], lambda f: f"{f['entidad__no_entidad']} {_corto(f['entidad__nombre_entidad'], 28)}", 10, sin="Sin fuente de financiamiento"),
        "por_trabajador": agrupar(["asignado_a__nombre", "asignado_a__grado"], lambda f: f"{f['asignado_a__grado']} {f['asignado_a__nombre']}", 12),
        "por_seccion": agrupar(["seccion__nombre"], lambda f: f["seccion__nombre"]),
        "serie": serie_temporal([c for _, c, _ in filas], list(fecha_term.values()), desde, hasta),
    }
