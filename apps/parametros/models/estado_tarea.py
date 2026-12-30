from django.core.validators import RegexValidator
from django.db import models


class EstadoTarea(models.Model):
    """Columnas del tablero de tareas diarias."""

    PENDIENTE = "pendiente"
    EN_CURSO = "en_curso"
    EN_REVISION = "en_revision"
    BLOQUEADA = "bloqueada"
    COMPLETADA = "completada"
    TIPOS = [
        (PENDIENTE, "Pendiente"),
        (EN_CURSO, "En curso"),
        (EN_REVISION, "En revisión"),
        (BLOQUEADA, "Bloqueada"),
        (COMPLETADA, "Completada"),
    ]

    tipo_estado = models.CharField("Estado", max_length=20, choices=TIPOS, unique=True)
    color_estado = models.CharField(
        "Color", max_length=7, default="#6c757d",
        validators=[RegexValidator(r"^#[0-9A-Fa-f]{6}$", "Use formato hexadecimal, ej: #198754.")],
    )
    orden = models.PositiveSmallIntegerField("Orden de la columna", default=0)

    class Meta:
        verbose_name = "Estado de tarea"
        verbose_name_plural = "Estados de tarea"
        ordering = ["orden"]

    def __str__(self):
        return self.get_tipo_estado_display()
