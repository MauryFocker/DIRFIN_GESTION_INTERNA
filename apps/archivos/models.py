import os
import uuid

from django.conf import settings
from django.db import models

FORMATOS = ("xml", "csv", "xlsx")


def _ruta(instance, filename):
    """Nombre aleatorio en disco: el nombre original se conserva en el modelo, no en la ruta."""
    return f"archivos_inf/{uuid.uuid4().hex}{os.path.splitext(filename)[1].lower()}"


class ArchivoInf(models.Model):
    """Un archivo subido para analizar. Su contenido vive en las versiones."""

    COMPROMISOS, CONTABILIDAD, DEVENGOS, EFECTIVO, CARTCONT = (
        "INF_COMPROMISOS", "INF_CONTABILIDAD", "INF_DEVENGOS", "INF_EFECTIVO", "INF_CARTCONT")
    TIPOS = [(t, t) for t in (COMPROMISOS, CONTABILIDAD, DEVENGOS, EFECTIVO, CARTCONT)]

    FAE, HOSPITAL, SAF = "FAE", "HOSPITAL", "SAF"
    UNIDADES = [(FAE, "ARCHIVOS INF FUERZA AÉREA"), (HOSPITAL, "ARCHIVOS INF HOSPITAL FACH"), (SAF, "ARCHIVOS INF SERVICIO AEROFOTOGRAMÉTRICO")]

    unidad_informante = models.CharField("Unidad que informa", max_length=10, choices=UNIDADES, db_index=True)
    tipo = models.CharField("Tipo de archivo", max_length=20, choices=TIPOS, db_index=True)
    nombre = models.CharField("Nombre original", max_length=200)
    formato = models.CharField(max_length=4)
    creado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Archivo XML/INF"
        verbose_name_plural = "Archivos XML/INF"
        ordering = ["-creado_en"]

    def __str__(self):
        return f"{self.tipo} · {self.nombre}"

    @property
    def actual(self):
        return self.versiones.order_by("-numero").first()


class VersionArchivo(models.Model):
    """Cada guardado es una versión nueva e inmutable: volver atrás = restaurar una anterior como versión nueva."""

    archivo = models.ForeignKey(ArchivoInf, on_delete=models.CASCADE, related_name="versiones")
    numero = models.PositiveIntegerField()
    contenido = models.FileField(upload_to=_ruta)
    etiqueta = models.CharField("Versión", max_length=15, blank=True, help_text="Texto libre de hasta 15 caracteres; vacío = v1, v2…")
    nota = models.TextField("Modificación")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Versión de archivo"
        verbose_name_plural = "Versiones de archivo"
        ordering = ["-numero"]
        constraints = [models.UniqueConstraint(fields=["archivo", "numero"], name="version_unica_por_archivo")]

    def __str__(self):
        return f"{self.archivo} {self.rotulo}"

    @property
    def rotulo(self):
        return self.etiqueta or f"v{self.numero}"

    @property
    def nombre_descarga(self):
        return self.archivo.nombre  # el nombre del archivo no cambia entre versiones


class ReglaArchivo(models.Model):
    """Valores que no deben aparecer en una etiqueta, para un tipo de archivo (se aplican al leer)."""

    tipo = models.CharField("Tipo de archivo", max_length=20, choices=ArchivoInf.TIPOS, db_index=True)
    etiqueta = models.CharField("Etiqueta", max_length=100, help_text="Nombre de la etiqueta XML (o encabezado de columna en CSV/XLSX).")
    valores_incorrectos = models.TextField("Valores incorrectos", help_text="Uno por línea.")
    activa = models.BooleanField("Activa", default=True)

    class Meta:
        verbose_name = "Regla de validación"
        verbose_name_plural = "Reglas de validación"
        ordering = ["tipo", "etiqueta"]
        constraints = [models.UniqueConstraint(fields=["tipo", "etiqueta"], name="regla_unica_por_tipo_y_etiqueta")]

    def __str__(self):
        return f"{self.tipo} · {self.etiqueta}"

    @property
    def valores(self):
        return [v for v in self.valores_incorrectos.split("\n") if v]
