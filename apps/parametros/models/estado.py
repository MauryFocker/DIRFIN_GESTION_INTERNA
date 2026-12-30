from django.core.validators import RegexValidator
from django.db import models


class EstadoTicket(models.Model):
    """Estados posibles de un ticket. El cambio real de estado de cada ticket
    (con su fecha) queda en tickets.HistorialTicket."""

    CREADO = "creado"
    ASIGNADO = "asignado"
    ACEPTADO = "aceptado"
    EN_CURSO = "en_curso"
    EN_REVISION = "en_revision"
    TERMINADO = "terminado"
    REABIERTO = "reabierto"
    TIPOS = [
        (CREADO, "Creado"),
        (ASIGNADO, "Asignado"),
        (ACEPTADO, "Aceptado"),
        (EN_CURSO, "En curso"),
        (EN_REVISION, "En revisión"),
        (TERMINADO, "Terminado"),
        (REABIERTO, "Reingresado"),
    ]

    tipo_estado = models.CharField("TIPO_ESTADO", max_length=20, choices=TIPOS, unique=True)
    color_estado = models.CharField(
        "COLOR_ESTADO", max_length=7, default="#6c757d",
        validators=[RegexValidator(r"^#[0-9A-Fa-f]{6}$", "Use formato hexadecimal, ej: #198754.")],
    )
    orden = models.PositiveSmallIntegerField("Orden en el flujo", default=0)
    fecha_actualiza = models.DateTimeField("FECHA_ACTUALIZA", auto_now=True)

    class Meta:
        verbose_name = "Estado de ticket"
        verbose_name_plural = "Estados de ticket"
        ordering = ["orden"]

    def __str__(self):
        return self.get_tipo_estado_display()
