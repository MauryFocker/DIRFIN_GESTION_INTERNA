from django.db import models

from .unidad import solo_3_digitos


class Entidad(models.Model):
    """Fuente de financiamiento asociada a los requerimientos."""

    no_entidad = models.CharField("NO_ENTIDAD", max_length=3, unique=True, validators=[solo_3_digitos])
    nombre_entidad = models.CharField("NOMBRE_ENTIDAD", max_length=150)
    activa = models.BooleanField("Activa", default=True)

    class Meta:
        verbose_name = "Entidad"
        verbose_name_plural = "Entidades"
        ordering = ["no_entidad"]

    def __str__(self):
        return f"{self.no_entidad} - {self.nombre_entidad}"
