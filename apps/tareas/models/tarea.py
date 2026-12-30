from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.utils import timezone

from apps.parametros.models import EstadoTarea, Seccion
from apps.trabajadores.models import Trabajador


class Tarea(models.Model):
    """Definición de una tarea diaria. No se consume: cada día genera una EjecucionTarea."""

    ALTA, MEDIA, BAJA = "alta", "media", "baja"
    PRIORIDADES = [(ALTA, "Alta"), (MEDIA, "Media"), (BAJA, "Baja")]

    titulo = models.CharField("Título", max_length=150)
    descripcion = models.TextField("Descripción", blank=True)
    seccion = models.ForeignKey(Seccion, on_delete=models.PROTECT, related_name="tareas", verbose_name="Sección")
    prioridad = models.CharField(max_length=5, choices=PRIORIDADES, default=MEDIA)
    hora_limite = models.TimeField("Hora límite", null=True, blank=True, help_text="Opcional: hora hasta la que debe estar completada cada día.")
    responsable_principal = models.ForeignKey(
        Trabajador, on_delete=models.SET_NULL, null=True, blank=True, related_name="tareas", verbose_name="Responsable principal")
    responsable_secundario = models.ForeignKey(
        Trabajador, on_delete=models.SET_NULL, null=True, blank=True, related_name="tareas_secundarias", verbose_name="Responsable secundario",
        help_text="Los responsables se mantienen cada día hasta que se cambien aquí.")
    dia_mes = models.PositiveSmallIntegerField(
        "Día del mes", null=True, blank=True, editable=False,
        help_text="Tarea mensual: solo se genera ese día de cada mes (si el mes es más corto, el último día). Vacío = diaria.")
    activa = models.BooleanField("Activa", default=True, help_text="Desmárcala para dejar de generar la tarea cada día (el historial se conserva).")
    creada_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+", editable=False)
    creada_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Tarea diaria"
        verbose_name_plural = "Tareas diarias"
        ordering = ["seccion", "hora_limite", "titulo"]

    def __str__(self):
        return self.titulo

    def clean(self):
        if self.responsable_secundario_id and not self.responsable_principal_id:
            raise ValidationError({"responsable_secundario": "Define primero el responsable principal."})
        if self.responsable_principal_id and self.responsable_principal_id == self.responsable_secundario_id:
            raise ValidationError({"responsable_secundario": "Debe ser distinto del responsable principal."})
        for campo in ("responsable_principal", "responsable_secundario"):
            t = getattr(self, campo)
            if t and self.seccion_id and self.seccion_id not in t.secciones_ids:
                raise ValidationError({campo: "El responsable pertenece a otra sección."})

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        # Un cambio de responsables rige desde hoy; los días anteriores conservan los suyos.
        EjecucionTarea.objects.filter(tarea=self, fecha=timezone.localdate()).update(
            responsable_principal_id=self.responsable_principal_id, responsable_secundario_id=self.responsable_secundario_id)


class HorarioTarea(models.Model):
    """Hora del día en que corresponde revisar la tarea (puede haber varias por día)."""

    tarea = models.ForeignKey(Tarea, on_delete=models.CASCADE, related_name="horarios")
    hora = models.TimeField("Hora de revisión")

    class Meta:
        verbose_name = "Horario de revisión"
        verbose_name_plural = "Horarios de revisión"
        ordering = ["hora"]
        constraints = [models.UniqueConstraint(fields=["tarea", "hora"], name="un_horario_por_tarea_y_hora")]

    def __str__(self):
        return f"{self.hora:%H:%M}"


class EjecucionTarea(models.Model):
    """La tarea de un día concreto: es la tarjeta del tablero. Una por tarea y día."""

    tarea = models.ForeignKey(Tarea, on_delete=models.CASCADE, related_name="ejecuciones")
    fecha = models.DateField(db_index=True)
    estado = models.ForeignKey(EstadoTarea, on_delete=models.PROTECT, related_name="+")
    responsable_principal = models.ForeignKey(Trabajador, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    responsable_secundario = models.ForeignKey(Trabajador, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    completada_en = models.DateTimeField(null=True, blank=True)
    actualizada_en = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Ejecución diaria"
        verbose_name_plural = "Ejecuciones diarias (historial)"
        ordering = ["-fecha", "tarea__hora_limite", "tarea__titulo"]
        constraints = [models.UniqueConstraint(fields=["tarea", "fecha"], name="una_ejecucion_por_tarea_y_dia")]

    def __str__(self):
        return f"{self.tarea} · {self.fecha:%d-%m-%Y} · {self.estado}"

    @transaction.atomic
    def mover(self, estado, usuario=None, observacion=""):
        """Cambia de columna y deja el movimiento en la trazabilidad."""
        if estado.pk == self.estado_id:
            return None
        anterior = self.estado
        self.estado = estado
        self.completada_en = timezone.now() if estado.tipo_estado == EstadoTarea.COMPLETADA else None
        self.save()
        return MovimientoTarea.objects.create(
            ejecucion=self, estado_anterior=anterior, estado_nuevo=estado, usuario=usuario, observacion=observacion.strip())


class MovimientoTarea(models.Model):
    """Trazabilidad diaria: cada cambio de columna de una tarjeta."""

    ejecucion = models.ForeignKey(EjecucionTarea, on_delete=models.CASCADE, related_name="movimientos")
    estado_anterior = models.ForeignKey(EstadoTarea, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    estado_nuevo = models.ForeignKey(EstadoTarea, on_delete=models.PROTECT, related_name="+")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    observacion = models.TextField("Observación", blank=True)
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Movimiento de tarea"
        verbose_name_plural = "Movimientos de tarea"
        ordering = ["fecha", "pk"]

    def __str__(self):
        return f"{self.ejecucion} : {self.estado_anterior or '—'} → {self.estado_nuevo}"


class RevisionTarea(models.Model):
    """Una revisión programada de la tarjeta del día; queda marcada con el momento exacto en que se hizo."""

    ejecucion = models.ForeignKey(EjecucionTarea, on_delete=models.CASCADE, related_name="revisiones")
    hora = models.TimeField("Hora programada")
    realizada_en = models.DateTimeField("Revisada el", null=True, blank=True)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")

    class Meta:
        verbose_name = "Revisión"
        verbose_name_plural = "Revisiones"
        ordering = ["hora"]
        constraints = [models.UniqueConstraint(fields=["ejecucion", "hora"], name="una_revision_por_hora")]

    def __str__(self):
        return f"{self.ejecucion} · {self.hora:%H:%M}"
