"""Lectura y edición de archivos INF (XML / CSV / XLSX). Reglas = valores que no deben aparecer en una etiqueta."""
import csv
import io
import re
import xml.etree.ElementTree as ET
from collections import Counter

MAX_LINEAS = 3000  # líneas de árbol que se dibujan; el archivo se guarda y analiza completo
MAX_FILAS = 1000   # filas de CSV/XLSX que se dibujan
_PELIGROSO = re.compile(rb"<!\s*(DOCTYPE|ENTITY)", re.I)  # evita entidades externas / expansión de entidades


def _parsear(data):
    """(raíz, {uri: prefijo}). Registra los prefijos originales para que al regrabar siga saliendo comun:Rut y no ns1:Rut."""
    if _PELIGROSO.search(data):
        raise ET.ParseError("El archivo declara DOCTYPE/ENTITY, no permitido por seguridad.")
    nsmap = {}
    for _, (prefijo, uri) in ET.iterparse(io.BytesIO(data), events=("start-ns",)):
        nsmap.setdefault(uri, prefijo)
        try:
            ET.register_namespace(prefijo, uri)
        except ValueError:  # prefijos tipo ns0 están reservados por ElementTree
            pass
    return ET.fromstring(data, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True, insert_pis=True))), nsmap


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def _nombre(tag, nsmap):
    """Nombre tal como se ve en el archivo: comun:Rut."""
    if tag.startswith("{"):
        uri, local = tag[1:].split("}", 1)
        p = nsmap.get(uri)
        return f"{p}:{local}" if p else local
    return tag


def _hijos(el):
    hijos = [c for c in el if isinstance(c.tag, str)]
    total, vistos, out = Counter(c.tag for c in hijos), Counter(), []
    for c in hijos:
        vistos[c.tag] += 1
        out.append((c, f"{c.tag}" + (f"[{vistos[c.tag]}]" if total[c.tag] > 1 else "")))
    return out


def _hojas(root):
    """(elemento, ruta) de cada etiqueta sin hijos, en orden de documento: ese orden numera las etiquetas."""
    def rec(el, ruta):
        hijos = _hijos(el)
        if not hijos:
            yield el, ruta
        for c, nombre in hijos:
            yield from rec(c, f"{ruta}/{nombre}")
    yield from rec(root, "/" + root.tag)


def _clave(el, nsmap, reglas, val):
    """Nombre de la regla que marca este valor como incorrecto (None si está bien)."""
    return next((k for k in (_local(el.tag), _nombre(el.tag, nsmap)) if val in reglas.get(k, ())), None)


def _hallazgos(root, nsmap, reglas):
    out, total = [], 0
    for i, (el, ruta) in enumerate(_hojas(root)):
        total = i + 1
        val = (el.text or "").strip()
        if clave := _clave(el, nsmap, reglas, val):
            out.append({"i": i, "ruta": ruta, "etiqueta": clave, "valor": val})
    return out, total


def _construir(el, nivel, nsmap, reglas, estado, coincide):
    """Líneas de árbol de un elemento (estilo visor XML). Los hijos repetidos (registros, detalles…) se descartan
    si `coincide` no los acepta; las etiquetas no repetidas (cabeceras, datos del registro) se muestran siempre."""
    nombre = _nombre(el.tag, nsmap)
    attrs = "".join(f' {_nombre(k, nsmap)}="{v}"' for k, v in el.attrib.items())
    hijos = _hijos(el)
    pad = nivel * 18
    if not hijos:
        i, val = estado["i"], (el.text or "").strip()
        estado["i"] += 1
        clave = _clave(el, nsmap, reglas, val)
        return [{"t": "hoja", "pad": pad, "tag": nombre + attrs, "cierre": nombre, "v": val, "i": i, "malo": clave is not None,
                 "etq": clave, "w": max(len(val) + 2, 8)}]
    repetidos = Counter(c.tag for c, _ in hijos)
    lineas = [{"t": "abre", "pad": pad, "tag": nombre + attrs}]
    for c, _ in hijos:
        sub = _construir(c, nivel + 1, nsmap, reglas, estado, coincide)  # siempre se recorre: así se numeran todas las etiquetas
        if repetidos[c.tag] > 1 and coincide and not coincide(sub):
            continue
        lineas += sub
    lineas.append({"t": "cierra", "pad": pad, "tag": nombre})
    return lineas


def _recortar(lineas):
    """Corta el dibujo cerca de MAX_LINEAS, en un cierre de etiqueta, y cierra las que quedaron abiertas."""
    if len(lineas) <= MAX_LINEAS:
        return lineas, False
    corte = next(k for k in range(MAX_LINEAS, len(lineas)) if lineas[k]["t"] == "cierra") + 1
    abiertas = []
    for l in lineas[:corte]:
        if l["t"] == "abre":
            abiertas.append(l)
        elif l["t"] == "cierra":
            abiertas.pop()
    return lineas[:corte] + [{"t": "mas", "pad": 18, "tag": "…"}] + [{"t": "cierra", "pad": o["pad"], "tag": o["tag"].split(" ")[0]} for o in reversed(abiertas)], True


def _texto_csv(data):
    for enc in ("utf-8-sig", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue


def agrupar(hallazgos):
    """Un grupo por (etiqueta, valor incorrecto) con su cantidad y algunas ubicaciones de ejemplo."""
    grupos = {}
    for h in hallazgos:
        g = grupos.setdefault((h["etiqueta"], h["valor"]), {"etiqueta": h["etiqueta"], "valor": h["valor"], "n": 0, "ejemplos": []})
        g["n"] += 1
        if len(g["ejemplos"]) < 30:
            g["ejemplos"].append(h)
    return sorted(grupos.values(), key=lambda g: (g["etiqueta"], g["valor"]))


def leer(data, formato, reglas=None, q="", solo_hallazgos=False):
    """{'formato','error','lineas'|'filas','total','truncado','hallazgos','grupos'} listo para pintar.
    Los hallazgos se buscan en TODO el archivo; solo el dibujo se recorta. Si hay hallazgos y solo_hallazgos,
    el árbol omite los registros repetidos que no los contienen."""
    reglas = reglas or {}
    out = {"formato": formato, "error": None, "lineas": [], "filas": [], "total": 0, "hallazgos": [], "truncado": False, "lineas_total": 0}
    try:
        if formato == "xml":
            root, nsmap = _parsear(data)
            out["hallazgos"], out["total"] = _hallazgos(root, nsmap, reglas)
            out["grupos"] = agrupar(out["hallazgos"])
            idx = {(g["etiqueta"], g["valor"]): k for k, g in enumerate(out["grupos"])}
            q = q.lower()
            if solo_hallazgos and out["hallazgos"] and q:
                coincide = lambda ls: any(l.get("malo") for l in ls) and any(l["t"] == "hoja" and (q in l["tag"].lower() or q in l["v"].lower()) for l in ls)
            elif solo_hallazgos and out["hallazgos"]:
                coincide = lambda ls: any(l.get("malo") for l in ls)
            elif q:
                coincide = lambda ls: any(l["t"] == "hoja" and (q in l["tag"].lower() or q in l["v"].lower()) for l in ls)
            else:
                coincide = None
            lineas = _construir(root, 0, nsmap, reglas, {"i": 0}, coincide)
            out["lineas_total"] = len(lineas)
            out["lineas"], out["truncado"] = _recortar(lineas)
            for l in out["lineas"]:
                if l.get("malo"):
                    l["g"] = idx[(l["etq"], l["v"])]
        else:
            if formato == "csv":
                txt = _texto_csv(data)
                try:
                    dialecto = csv.Sniffer().sniff(txt[:4096], delimiters=";,\t|")
                except csv.Error:
                    dialecto = csv.excel
                filas = list(csv.reader(io.StringIO(txt), dialecto))
            else:
                from openpyxl import load_workbook
                hoja = load_workbook(io.BytesIO(data), read_only=True, data_only=True).worksheets[0]
                filas = [["" if c is None else str(c) for c in f] for f in hoja.iter_rows(values_only=True)]
            out.update(filas=filas[:MAX_FILAS], total=len(filas), truncado=len(filas) > MAX_FILAS)
            if filas:  # la primera fila son los encabezados = nombres de etiqueta
                cols = [(k, h.strip()) for k, h in enumerate(filas[0]) if h.strip() in reglas]
                for n, fila in enumerate(filas[1:], start=2):
                    for k, h in cols:
                        if k < len(fila) and fila[k].strip() in reglas[h]:
                            out["hallazgos"].append({"i": None, "ruta": f"Fila {n}, columna {h}", "etiqueta": h, "valor": fila[k].strip()})
            out["grupos"] = agrupar(out["hallazgos"])
    except ET.ParseError as e:
        out["error"] = f"XML mal formado: {e}"
    except Exception as e:  # archivo corrupto / no es un xlsx real, etc.
        out["error"] = f"No se pudo leer el archivo ({type(e).__name__})."
    out.setdefault("grupos", [])
    return out


def reemplazar_xml(data, grupos, individuales=None):
    """grupos: {(etiqueta, valor_incorrecto): nuevo}; individuales: {n° de etiqueta: nuevo} (gana sobre el grupo).
    Devuelve (bytes, resumen[str], total de valores cambiados)."""
    individuales = individuales or {}
    root, nsmap = _parsear(data)
    cuenta = Counter()
    for i, (el, _) in enumerate(_hojas(root)):
        loc, nombre, viejo = _local(el.tag), _nombre(el.tag, nsmap), (el.text or "").strip()
        if i in individuales:
            nuevo = individuales[i]
        else:
            nuevo = next((grupos[(k, viejo)] for k in (loc, nombre) if (k, viejo) in grupos), None)
        if nuevo is not None and nuevo != viejo:
            el.text = nuevo
            cuenta[(nombre, viejo, nuevo)] += 1
    resumen = [f"{e} «{a}» → «{b}» ({n})" for (e, a, b), n in cuenta.items()]
    m = re.match(rb'\s*<\?xml[^>]*encoding=["\']([\w.-]+)', data)
    return ET.tostring(root, encoding=m[1].decode() if m else "utf-8", xml_declaration=True), resumen, sum(cuenta.values())
