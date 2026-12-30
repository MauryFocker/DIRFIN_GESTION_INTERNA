from django.conf import settings
from django.db import models


class RegistroAcceso(models.Model):
    """Bitácora de ingresos, salidas y cambios de contraseña."""

    LOGIN = "login"
    LOGOUT = "logout"
    CAMBIO_PASSWORD = "cambio_password"
    LOGIN_FALLIDO = "login_fallido"
    EVENTOS = [
        (LOGIN, "Ingreso"),
        (LOGOUT, "Salida"),
        (CAMBIO_PASSWORD, "Cambio de contraseña"),
        (LOGIN_FALLIDO, "Intento fallido"),
    ]

    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="accesos")
    rut_ingresado = models.CharField("RUT ingresado", max_length=30, blank=True)
    evento = models.CharField(max_length=20, choices=EVENTOS, db_index=True)
    fecha = models.DateTimeField(auto_now_add=True, db_index=True)
    ip = models.GenericIPAddressField("IP", null=True, blank=True)
    navegador = models.CharField(max_length=200, blank=True)

    class Meta:
        verbose_name = "Registro de acceso"
        verbose_name_plural = "Registros de acceso"
        ordering = ["-fecha", "-pk"]

    def __str__(self):
        return f"{self.get_evento_display()} · {self.rut_ingresado or self.usuario} · {self.fecha:%d-%m-%Y %H:%M}"
