from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.db import models, transaction
from django.db.models import Max

from apps.parametros.models import CategoriaTicket, Entidad, EstadoTicket, Grado, Modulo, Seccion, SubCategoria, Unidad
from apps.trabajadores.models import Trabajador

from .notificacion import Notificacion

MAX_ADJUNTO_MB = 10


def estado_inicial():
    """PK del estado 'Creado' (default de un ticket nuevo)."""
    return EstadoTicket.objects.filter(tipo_estado=EstadoTicket.CREADO).values_list("pk", flat=True).first()


class Ticket(models.Model):
    ALTA, MEDIA, BAJA = "alta", "media", "baja"
    PRIORIDADES = [(ALTA, "Alta"), (MEDIA, "Media"), (BAJA, "Baja")]

    unidad = models.ForeignKey(Unidad, on_delete=models.PROTECT, related_name="tickets")
    entidad = models.ForeignKey(Entidad, on_delete=models.PROTECT, null=True, blank=True, related_name="tickets")
    categoria = models.ForeignKey(CategoriaTicket, on_delete=models.PROTECT, related_name="tickets")
    seccion = models.ForeignKey(Seccion, on_delete=models.PROTECT, related_name="tickets", editable=False)
    subcategoria = models.ForeignKey(SubCategoria, on_delete=models.PROTECT, null=True, blank=True, related_name="tickets", verbose_name="Sub-categoría")
    modulo = models.ForeignKey(Modulo, on_delete=models.PROTECT, null=True, blank=True, related_name="tickets")
    nombre_programa = models.CharField(
        "Programa / reporte", max_length=100, blank=True,
        help_text="Nombre alfanumérico del programa o reporte, según la categoría.",
    )
    grado_solicitante = models.ForeignKey(Grado, on_delete=models.PROTECT, null=True, blank=True, related_name="tickets", verbose_name="Grado del solicitante")
    numero = models.PositiveIntegerField("N° interno", null=True, editable=False, help_text="Correlativo dentro de la sección.")
    origen = models.ForeignKey(
        "self", on_delete=models.PROTECT, null=True, blank=True, editable=False, related_name="anexos",
        verbose_name="Anexado desde",
    )
    solicitante = models.CharField("Nombre del solicitante", max_length=150)
    descripcion = models.TextField("Descripción")
    estado = models.ForeignKey(EstadoTicket, on_delete=models.PROTECT, related_name="tickets", default=estado_inicial)
    asignado_a = models.ForeignKey(
        Trabajador, on_delete=models.PROTECT, null=True, blank=True, related_name="tickets", verbose_name="Asignado a",
    )
    prioridad = models.CharField("Importancia", max_length=5, choices=PRIORIDADES, blank=True)
    observacion = models.TextField("OBSERVACIÓN", blank=True)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-creado_en"]
        constraints = [models.UniqueConstraint(fields=["seccion", "numero"], name="ticket_numero_unico_por_seccion")]

    def __str__(self):
        return f"{self.codigo} · {self.categoria.nombre[:40]}"

    @property
    def codigo(self):
        """N° de ticket visible: prefijo de la sección + correlativo (BD-001)."""
        if not self.numero:
            return f"#{self.pk}"
        s = self.seccion
        return f"{s.codigo or s.nombre[:2].upper()}-{self.numero:03d}"

    def familia(self):
        """Ticket raíz y todos sus anexos (trazabilidad completa), raíz primero."""
        raiz = self
        while raiz.origen_id:
            raiz = raiz.origen
        out, frontera = [raiz], [raiz]
        while frontera:
            frontera = list(Ticket.objects.filter(origen__in=frontera).select_related("seccion", "estado", "asignado_a", "categoria"))
            out += frontera
        return out

    @property
    def solicitante_completo(self):
        return f"{self.grado_solicitante} {self.solicitante}" if self.grado_solicitante_id else self.solicitante

    def clean(self):
        extra = self.categoria.dato_extra if self.categoria_id else None
        if extra == CategoriaTicket.MODULO and not self.modulo_id:
            raise ValidationError({"modulo": "Esta categoría requiere seleccionar un módulo."})
        if extra in (CategoriaTicket.PROGRAMA, CategoriaTicket.REPORTE, CategoriaTicket.PROGRAMA_NUEVO):
            if not self.nombre_programa.strip():
                raise ValidationError({"nombre_programa": "Esta categoría requiere indicar el nombre."})
            if not self.nombre_programa.replace("_", "").replace("-", "").replace(".", "").isalnum():
                raise ValidationError({"nombre_programa": "Debe ser alfanumérico."})
        if self.subcategoria_id and self.categoria_id and self.subcategoria.seccion_id != self.categoria.seccion_id:
            raise ValidationError({"subcategoria": "La sub-categoría pertenece a otra sección."})
        if self.asignado_a_id and self.categoria_id and self.categoria.seccion_id not in self.asignado_a.secciones_ids:
            raise ValidationError({"asignado_a": "El trabajador pertenece a otra sección."})

    @transaction.atomic
    def save(self, *args, **kwargs):
        """Fija la sección desde la categoría y registra en el historial la
        creación y cada cambio de estado o de asignación."""
        self.seccion_id = self.categoria.seccion_id
        if self.pk is None:  # correlativo por sección; el bloqueo de la fila evita repetidos con altas simultáneas
            Seccion.objects.select_for_update().get(pk=self.seccion_id)
            self.numero = (Ticket.objects.filter(seccion_id=self.seccion_id).aggregate(m=Max("numero"))["m"] or 0) + 1
        previo = Ticket.objects.filter(pk=self.pk).first() if self.pk else None
        super().save(*args, **kwargs)
        if previo is None or previo.estado_id != self.estado_id or previo.asignado_a_id != self.asignado_a_id:
            h = HistorialTicket.objects.create(
                ticket=self,
                estado_anterior=previo.estado if previo else None,
                estado_nuevo=self.estado,
                asignado_a=self.asignado_a,
                usuario=getattr(self, "_usuario", None),
                observacion=getattr(self, "_obs_historial", ""),
            )
            Notificacion.avisar(self, h)


class HistorialTicket(models.Model):
    """Trazabilidad: una fila por creación, cambio de estado o reasignación."""

    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name="historial")
    estado_anterior = models.ForeignKey(EstadoTicket, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    estado_nuevo = models.ForeignKey(EstadoTicket, on_delete=models.PROTECT, related_name="+")
    asignado_a = models.ForeignKey(Trabajador, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    observacion = models.TextField("OBSERVACIÓN", blank=True)
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Historial de ticket"
        verbose_name_plural = "Historial de tickets"
        ordering = ["fecha", "pk"]

    def __str__(self):
        return f"Ticket {self.ticket.codigo}: {self.estado_anterior or '—'} → {self.estado_nuevo}"


def _valida_tamano(archivo):
    if archivo.size > MAX_ADJUNTO_MB * 1024 * 1024:
        raise ValidationError(f"El archivo supera {MAX_ADJUNTO_MB} MB.")


class AdjuntoTicket(models.Model):
    """Documento o imagen de respaldo (correo, pantallazo, PDF)."""

    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name="adjuntos")
    archivo = models.FileField(
        upload_to="tickets/%Y/%m/",
        validators=[
            FileExtensionValidator(["png", "jpg", "jpeg", "gif", "webp", "pdf", "eml", "msg", "txt", "docx", "xlsx"]),
            _valida_tamano,
        ],
    )
    descripcion = models.CharField(max_length=200, blank=True)
    subido_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    subido_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Adjunto de ticket"
        verbose_name_plural = "Adjuntos de ticket"
        ordering = ["-subido_en"]

    def __str__(self):
        return self.descripcion or self.archivo.name
