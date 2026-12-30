from django.db import models

from .seccion import Seccion


class Modulo(models.Model):
    """Módulo del sistema en el que trabajan los operadores."""

    nombre = models.CharField("Módulo", max_length=100, unique=True)
    activo = models.BooleanField("Activo", default=True)

    class Meta:
        verbose_name = "Módulo"
        verbose_name_plural = "Módulos"
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre


class SubCategoria(models.Model):
    """Tipo de trabajo que clasifica un ticket dentro de una sección (p. ej. Contabilidad)."""

    seccion = models.ForeignKey(Seccion, on_delete=models.PROTECT, related_name="subcategorias", verbose_name="Sección")
    nombre = models.CharField("Sub-categoría", max_length=100)
    activa = models.BooleanField("Activa", default=True)

    class Meta:
        verbose_name = "Sub-categoría"
        verbose_name_plural = "Sub-categorías"
        ordering = ["seccion", "nombre"]
        constraints = [models.UniqueConstraint(fields=["seccion", "nombre"], name="subcategoria_unica_por_seccion")]

    def __str__(self):
        return self.nombre


class CategoriaTicket(models.Model):
    """Categoría específica del ticket, ligada a una sección."""

    SIN_DATO = "ninguno"
    MODULO = "modulo"
    PROGRAMA = "programa"
    REPORTE = "reporte"
    PROGRAMA_NUEVO = "programa_nuevo"
    DATOS_EXTRA = [
        (SIN_DATO, "Sin dato adicional"),
        (MODULO, "Seleccionar un módulo registrado"),
        (PROGRAMA, "Nombre de programa existente"),
        (REPORTE, "Nombre de reporte existente"),
        (PROGRAMA_NUEVO, "Nombre de programa nuevo"),
    ]

    seccion = models.ForeignKey(Seccion, on_delete=models.PROTECT, related_name="categorias", verbose_name="Sección")
    nombre = models.CharField("Categoría", max_length=150)
    dato_extra = models.CharField(
        "Dato adicional requerido", max_length=20, choices=DATOS_EXTRA, default=SIN_DATO,
        help_text="Qué debe indicar el solicitante al elegir esta categoría.",
    )
    activa = models.BooleanField("Activa", default=True)

    class Meta:
        verbose_name = "Categoría de ticket"
        verbose_name_plural = "Categorías de ticket"
        ordering = ["seccion", "nombre"]
        constraints = [models.UniqueConstraint(fields=["seccion", "nombre"], name="categoria_unica_por_seccion")]

    def __str__(self):
        return f"{self.seccion} - {self.nombre}"
