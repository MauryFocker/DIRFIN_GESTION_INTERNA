"""Generación diaria de tarjetas. Es idempotente: se puede llamar cuantas veces se quiera."""
import calendar
from datetime import timedelta

from django.utils import timezone

from apps.parametros.models import EstadoTarea

from apps.frontend.periodos import a_datetime

from .models import EjecucionTarea, HorarioTarea, RevisionTarea, Tarea


def asegurar_ejecuciones(fecha=None):
    """Crea, en estado Pendiente, la tarjeta del día para cada tarea activa que aún no la tenga.
    Devuelve la cantidad creada. Así la tarjeta 'se reinicia' cada día sin perder el historial."""
    fecha = fecha or timezone.localdate()
    pendiente = EstadoTarea.objects.filter(tipo_estado=EstadoTarea.PENDIENTE).first()
    if pendiente is None:
        return 0
    existentes = set(EjecucionTarea.objects.filter(fecha=fecha).values_list("tarea_id", flat=True))
    ultimo_dia = calendar.monthrange(fecha.year, fecha.month)[1]
    nuevas = [
        EjecucionTarea(tarea=t, fecha=fecha, estado=pendiente,
                       responsable_principal_id=t.responsable_principal_id, responsable_secundario_id=t.responsable_secundario_id)
        for t in Tarea.objects.filter(activa=True, creada_en__lt=a_datetime(fecha + timedelta(days=1))).exclude(pk__in=existentes)
        if t.dia_mes is None or min(t.dia_mes, ultimo_dia) == fecha.day  # mensual: solo su día
    ]
    EjecucionTarea.objects.bulk_create(nuevas, ignore_conflicts=True)  # ignore_conflicts: dos usuarios abriendo a la vez
    sincronizar_revisiones(fecha)
    return len(nuevas)


def sincronizar_revisiones(fecha):
    """Deja las revisiones del día iguales a los horarios vigentes de cada tarea: crea las que faltan y
    quita las que ya no corresponden y no se habían marcado (las marcadas son registro y no se tocan)."""
    ejecuciones = dict(EjecucionTarea.objects.filter(fecha=fecha).values_list("pk", "tarea_id"))
    horarios = {}
    for tarea_id, hora in HorarioTarea.objects.filter(tarea_id__in=set(ejecuciones.values())).values_list("tarea_id", "hora"):
        horarios.setdefault(tarea_id, set()).add(hora)
    deseadas = {(e, h) for e, t in ejecuciones.items() for h in horarios.get(t, ())}
    actuales = {(e, h): (pk, hecha) for pk, e, h, hecha in
                RevisionTarea.objects.filter(ejecucion_id__in=ejecuciones).values_list("pk", "ejecucion_id", "hora", "realizada_en")}
    RevisionTarea.objects.bulk_create([RevisionTarea(ejecucion_id=e, hora=h) for e, h in deseadas - actuales.keys()], ignore_conflicts=True)
    sobran = [pk for k, (pk, hecha) in actuales.items() if k not in deseadas and hecha is None]
    RevisionTarea.objects.filter(pk__in=sobran).delete()
