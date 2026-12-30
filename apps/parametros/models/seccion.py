from django.db import models


class Seccion(models.Model):
    """Sección que segrega los tipos de soporte del departamento."""

    nombre = models.CharField("Sección", max_length=50, unique=True)
    codigo = models.CharField("Código de ticket", max_length=4, blank=True, help_text="Prefijo de la numeración de tickets (ej. BD → BD-001).")
    activa = models.BooleanField("Activa", default=True)

    class Meta:
        verbose_name = "Sección"
        verbose_name_plural = "Secciones"
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre
