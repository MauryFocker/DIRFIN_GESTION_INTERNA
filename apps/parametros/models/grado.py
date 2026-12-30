from django.db import models


class Grado(models.Model):
    """Grado jerárquico del solicitante de un ticket."""

    abreviacion = models.CharField("Abreviación", max_length=10, unique=True)
    nombre = models.CharField("Nombre", max_length=60)
    activo = models.BooleanField("Activo", default=True)

    class Meta:
        verbose_name = "Grado"
        verbose_name_plural = "Grados"
        ordering = ["pk"]  # el orden de carga es el jerárquico

    def __str__(self):
        return self.abreviacion
