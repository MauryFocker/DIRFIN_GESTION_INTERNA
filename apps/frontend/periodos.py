"""Cálculo de períodos (semanal ... anual). Pensado para reutilizarse en la
futura planificación de tareas (se podrán agregar 'diaria', etc.)."""
from datetime import date, datetime, time, timedelta

from django.utils import timezone

TIPOS = [
    ("semanal", "Semanal"),
    ("mensual", "Mensual"),
    ("trimestral", "Trimestral"),
    ("semestral", "Semestral"),
    ("anual", "Anual"),
]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
         "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


def fmt(d):
    return d.strftime("%d-%m-%Y")


def _mes(anio, mes):
    """Primer día del mes, aceptando mes 13 = enero del año siguiente."""
    return date(anio + (mes - 1) // 12, (mes - 1) % 12 + 1, 1)


def rango(tipo, ref):
    """Devuelve (desde, hasta_exclusivo, etiqueta) del período que contiene `ref`."""
    if tipo == "semanal":
        d = ref - timedelta(days=ref.weekday())
        h = d + timedelta(days=7)
        return d, h, f"Semana del {fmt(d)} al {fmt(h - timedelta(days=1))}"
    if tipo == "mensual":
        d = ref.replace(day=1)
        return d, _mes(d.year, d.month + 1), f"{MESES[d.month - 1].capitalize()} de {d.year}"
    if tipo == "trimestral":
        q = (ref.month - 1) // 3
        d = _mes(ref.year, q * 3 + 1)
        return d, _mes(ref.year, q * 3 + 4), f"Trimestre {q + 1} de {ref.year}"
    if tipo == "semestral":
        s = (ref.month - 1) // 6
        d = _mes(ref.year, s * 6 + 1)
        return d, _mes(ref.year, s * 6 + 7), f"Semestre {s + 1} de {ref.year}"
    if tipo == "anual":
        return date(ref.year, 1, 1), date(ref.year + 1, 1, 1), f"Año {ref.year}"
    raise ValueError(f"Tipo de período desconocido: {tipo}")


def a_datetime(d):
    """Inicio del día `d` en la zona horaria del proyecto (America/Santiago)."""
    return timezone.make_aware(datetime.combine(d, time.min))
