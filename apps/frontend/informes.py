"""Generación del reporte PDF (ReportLab, sin dependencias del sistema)."""
from datetime import timedelta

from django.utils import timezone
from reportlab.graphics.charts.barcharts import HorizontalBarChart, VerticalBarChart
from reportlab.graphics.charts.piecharts import Pie
from reportlab.graphics.shapes import Drawing, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from pathlib import Path

from . import periodos
from .estadisticas import PALETA, resumen

NAVY, REFLEX, AZUL, GRIS = colors.HexColor("#041E42"), colors.HexColor("#001489"), colors.HexColor("#0057B8"), colors.HexColor("#CCCCCC")
ANCHO = A4[0] - 4 * cm
LOGO = Path(__file__).parent / "static" / "frontend" / "img" / "logo.png"

_ss = getSampleStyleSheet()
H1 = ParagraphStyle("h1", parent=_ss["Title"], fontName="Helvetica-Bold", fontSize=20, textColor=NAVY, alignment=0, spaceAfter=2)
H2 = ParagraphStyle("h2", parent=_ss["Heading2"], fontName="Helvetica-Bold", fontSize=13, textColor=AZUL, spaceBefore=14, spaceAfter=6, keepWithNext=1)
H3 = ParagraphStyle("h3", parent=_ss["Heading1"], fontName="Helvetica-Bold", fontSize=16, textColor=NAVY, spaceAfter=4)
TXT = ParagraphStyle("txt", parent=_ss["Normal"], fontName="Helvetica", fontSize=9, textColor=NAVY, leading=12)
CELDA = ParagraphStyle("celda", parent=TXT, fontSize=7.5, leading=9)
KPI_N = ParagraphStyle("kn", parent=TXT, fontName="Helvetica-Bold", fontSize=20, textColor=AZUL, alignment=TA_CENTER, leading=24)
KPI_L = ParagraphStyle("kl", parent=TXT, fontSize=8, alignment=TA_CENTER, textColor=colors.HexColor("#555555"))
VACIO = Paragraph("Sin datos para el período.", TXT)


def _tabla(filas, anchos, cabecera=True, zebra=True):
    t = Table(filas, colWidths=anchos, repeatRows=1 if cabecera else 0)
    est = [
        ("FONT", (0, 0), (-1, -1), "Helvetica", 8), ("TEXTCOLOR", (0, 0), (-1, -1), NAVY),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LINEBELOW", (0, 0), (-1, -1), 0.25, GRIS),
        ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]
    if cabecera:
        est += [("BACKGROUND", (0, 0), (-1, 0), NAVY), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8)]
    if zebra:
        est += [("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F2F5FA")])]
    t.setStyle(TableStyle(est))
    return t


def _kpis(r):
    datos = [(r["total"], "Tickets creados"), (r["terminados"], "Terminados"), (r["abiertos"], "Pendientes"),
             (f"{r['pct_terminados']}%", "Cumplimiento"), (r["promedio"], "Tiempo prom. de resolución"),
             (f"{r['reabiertos']} ({r['reaperturas']})", "Reingresados (reingresos)")]
    t = Table([[Paragraph(str(n), KPI_N) for n, _ in datos], [Paragraph(l, KPI_L) for _, l in datos]], colWidths=[ANCHO / 6] * 6)
    t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.5, GRIS), ("INNERGRID", (0, 0), (-1, -1), 0.25, GRIS),
                           ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F2F5FA")), ("TOPPADDING", (0, 0), (-1, -1), 6)]))
    return t


def _torta(items):
    """items: [(etiqueta, valor, color)] — torta con leyenda propia."""
    items = [i for i in items if i[1] > 0]
    if not items:
        return VACIO
    d = Drawing(ANCHO, 4.6 * cm)
    p = Pie()
    p.x, p.y, p.width, p.height = 10, 5, 4.2 * cm, 4.2 * cm
    p.data = [i[1] for i in items]
    p.labels = None
    p.sideLabels = False
    p.slices.strokeColor = colors.white
    for k, i in enumerate(items):
        p.slices[k].fillColor = colors.HexColor(i[2])
    d.add(p)
    total = sum(i[1] for i in items)
    y = 4.2 * cm
    for etiqueta, valor, color in items:
        d.add(Rect(6 * cm, y - 2, 8, 8, fillColor=colors.HexColor(color), strokeColor=None))
        d.add(String(6 * cm + 14, y, f"{etiqueta}: {valor} ({round(100 * valor / total)}%)", fontName="Helvetica", fontSize=8, fillColor=NAVY))
        y -= 0.62 * cm
    return d


def _barras_h(items):
    if not items:
        return VACIO
    alto = max(3 * cm, len(items) * 0.75 * cm + 0.8 * cm)
    d = Drawing(ANCHO, alto)
    c = HorizontalBarChart()
    c.x, c.y, c.width, c.height = 190, 10, ANCHO - 230, alto - 20
    c.data = [[i["n"] for i in reversed(items)]]
    c.categoryAxis.categoryNames = [i["etiqueta"] for i in reversed(items)]
    c.categoryAxis.labels.fontName, c.categoryAxis.labels.fontSize = "Helvetica", 7.5
    c.categoryAxis.labels.fillColor = NAVY
    c.valueAxis.valueMin = 0
    c.valueAxis.labels.fontSize = 7
    c.valueAxis.valueStep = max(1, max(i["n"] for i in items) // 5 or 1)
    c.bars[0].fillColor = AZUL
    c.barLabelFormat = "%d"
    c.barLabels.fontSize = 7
    c.barLabels.nudge = 7
    c.barWidth = 9
    d.add(c)
    return d


def _evolucion(serie):
    if not serie["etiquetas"] or not (any(serie["creados"]) or any(serie["terminados"])):
        return VACIO
    d = Drawing(ANCHO, 5.2 * cm)
    c = VerticalBarChart()
    c.x, c.y, c.width, c.height = 30, 25, ANCHO - 50, 5.2 * cm - 45
    c.data = [serie["creados"], serie["terminados"]]
    c.categoryAxis.categoryNames = serie["etiquetas"]
    c.categoryAxis.labels.fontSize = 6.5
    if len(serie["etiquetas"]) > 14:
        c.categoryAxis.labels.angle, c.categoryAxis.labels.boxAnchor, c.categoryAxis.labels.dy = 45, "ne", -2
    c.valueAxis.valueMin = 0
    c.valueAxis.labels.fontSize = 7
    c.bars[0].fillColor, c.bars[1].fillColor = AZUL, colors.HexColor("#198754")
    c.groupSpacing = 4
    d.add(c)
    for k, (txt, col) in enumerate([("Creados", AZUL), ("Terminados", colors.HexColor("#198754"))]):
        d.add(Rect(ANCHO - 160 + k * 80, 5.2 * cm - 12, 8, 8, fillColor=col, strokeColor=None))
        d.add(String(ANCHO - 148 + k * 80, 5.2 * cm - 11, txt, fontName="Helvetica", fontSize=8, fillColor=NAVY))
    return d


def _tabla_conteo(items, titulo_col):
    if not items:
        return VACIO
    filas = [[titulo_col, "Tickets"]] + [[i["etiqueta"], i["n"]] for i in items]
    return _tabla(filas, [ANCHO - 3 * cm, 3 * cm])


def _listado(qs):
    filas = [["N°", "Fecha", "Categoría", "Unidad", "Solicitante", "Asignado", "Estado"]]
    for t in qs.select_related("categoria", "unidad", "asignado_a", "estado", "seccion").order_by("creado_en"):
        filas.append([
            t.codigo, timezone.localtime(t.creado_en).strftime("%d-%m-%y"),
            Paragraph(t.categoria.nombre[:70], CELDA), Paragraph(f"{t.unidad.no_cia} {t.unidad.nombre_cia}"[:40], CELDA),
            Paragraph(t.solicitante_completo[:40], CELDA), Paragraph(str(t.asignado_a or "—"), CELDA), str(t.estado),
        ])
    if len(filas) == 1:
        return VACIO
    anchos = [1.5 * cm, 1.7 * cm, 4.2 * cm, 3.4 * cm, 2.6 * cm, 2.4 * cm, 1.2 * cm]
    anchos[-1] = ANCHO - sum(anchos[:-1])
    return _tabla(filas, anchos)


def _bloque(titulo, qs, desde, hasta, incluir, con_listado):
    r = resumen(qs, desde, hasta)
    f = [Paragraph(titulo, H3)]
    if "resumen" in incluir:
        f += [_kpis(r), Spacer(1, 6)]
        if len(r["por_seccion"]) > 1:
            f += [Paragraph("Por sección", H2), _tabla_conteo(r["por_seccion"], "Sección")]
    if "estado" in incluir:
        f += [Paragraph("Tickets por estado", H2), _torta([(e["estado"], e["n"], e["color"]) for e in r["por_estado"]])]
    if "categoria" in incluir:
        f += [Paragraph("Tickets por categoría", H2), _barras_h(r["por_categoria"])]
    if "unidad" in incluir:
        f += [Paragraph("Tickets por unidad solicitante (top 10)", H2), _tabla_conteo(r["por_unidad"], "Unidad")]
    if "trabajador" in incluir:
        f += [Paragraph("Carga por trabajador", H2), _tabla_conteo(r["por_trabajador"], "Trabajador")]
    if "evolucion" in incluir:
        f += [Paragraph("Evolución en el tiempo", H2), _evolucion(r["serie"])]
    if "listado" in incluir and con_listado:
        f += [Paragraph("Listado de tickets", H2), _listado(qs)]
    return f


def generar_pdf(buffer, *, usuario, qs_base, secciones, tipo, referencia, incluir):
    desde, hasta, etiqueta = periodos.rango(tipo, referencia)
    qs = qs_base.filter(creado_en__gte=periodos.a_datetime(desde), creado_en__lt=periodos.a_datetime(hasta))
    nombres = " + ".join(s.nombre for s in secciones)
    generado = timezone.localtime().strftime("%d-%m-%Y %H:%M")
    quien = usuario.get_full_name() or usuario.get_username()

    def pie(canvas, doc):
        canvas.saveState()
        canvas.setFillColor(NAVY)
        canvas.rect(0, A4[1] - 0.6 * cm, A4[0], 0.6 * cm, stroke=0, fill=1)
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(colors.HexColor("#555555"))
        canvas.drawString(2 * cm, 1.1 * cm, f"Tickets D.A.I · {nombres} · {etiqueta}")
        canvas.drawRightString(A4[0] - 2 * cm, 1.1 * cm, f"Página {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=1.8 * cm, bottomMargin=1.8 * cm,
                            title=f"Reporte {tipo} · {etiqueta}", author="Tickets D.A.I")
    textos = [
        Paragraph("TICKETS D.A.I", H1),
        Paragraph(f"Reporte {dict(periodos.TIPOS)[tipo].lower()} · <b>{etiqueta}</b>", ParagraphStyle("s", parent=TXT, fontSize=12, leading=16)),
        Paragraph(f"Departamento: {nombres}<br/>Período: {periodos.fmt(desde)} al {periodos.fmt(hasta - timedelta(days=1))}<br/>"
                  f"Generado por {quien} el {generado}", TXT),
    ]
    if LOGO.exists():
        cab = Table([[Image(str(LOGO), width=2.2 * cm, height=2.3 * cm), textos]], colWidths=[2.8 * cm, ANCHO - 2.8 * cm])
        cab.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
        hist = [cab, Spacer(1, 10)]
    else:
        hist = textos + [Spacer(1, 10)]
    bloques = []
    if len(secciones) > 1:
        bloques.append(("Consolidado DAI", qs.filter(seccion__in=secciones), False))
    bloques += [(s.nombre, qs.filter(seccion=s), True) for s in secciones]
    for i, (titulo, q, listado) in enumerate(bloques):
        if i:
            hist.append(PageBreak())
        hist += _bloque(titulo, q, desde, hasta, set(incluir), listado)
    doc.build(hist, onFirstPage=pie, onLaterPages=pie)
