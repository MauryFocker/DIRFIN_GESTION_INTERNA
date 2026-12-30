from django.core.validators import RegexValidator
from django.db import models

solo_3_digitos = RegexValidator(r"^\d{3}$", "Debe tener exactamente 3 dígitos.")
# Excepción exclusiva: REGIMIENTO se identifica solo como "26" (el "026" es de la IIa Brigada Aérea).
codigo_unidad = RegexValidator(r"^(\d{3}|26)$", "Debe tener exactamente 3 dígitos (única excepción: 26).")


class Unidad(models.Model):
    """Unidad que solicita soporte o requerimientos."""

    no_cia = models.CharField("NO_CIA", max_length=3, unique=True, validators=[codigo_unidad])
    nombre_cia = models.CharField("NOMBRE_CIA", max_length=150)
    activa = models.BooleanField("Activa", default=True)

    class Meta:
        verbose_name = "Unidad"
        verbose_name_plural = "Unidades"
        ordering = ["no_cia"]

    def __str__(self):
        return f"{self.no_cia} - {self.nombre_cia}"
