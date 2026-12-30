from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.validators import RegexValidator
from django.db import models, transaction

from .acceso import RegistroAcceso  # noqa: F401


class Trabajador(models.Model):
    """Personal del departamento al que se asignan tickets."""

    OPERADOR = "operador"
    JEFE = "jefe"
    CONTABLE = "contable"
    ROLES = [
        (OPERADOR, "Operador (solo su sección)"),
        (JEFE, "Jefe DAI (ambas secciones y reportes globales)"),
        (CONTABLE, "Contable (Contabilidad: cierres anual y mensual)"),
    ]

    rut = models.CharField(
        "RUT", max_length=9, unique=True, null=True,
        validators=[RegexValidator(r"^(\d{9}|\d{8}[kK])$", "El RUT debe tener 9 caracteres: dígitos, y el último puede ser K.")],
        help_text="9 caracteres sin puntos ni guion (ej. 12345678K). Es el usuario con que ingresa al sistema.",
    )
    grado = models.CharField(
        "GRADO", max_length=3,
        validators=[RegexValidator(r"^[A-Za-z0-9]{1,3}$", "Máximo 3 caracteres alfanuméricos.")],
        help_text="Grado jerárquico (hasta 3 caracteres alfanuméricos).",
    )
    nombre = models.CharField("NOMBRE", max_length=150)
    seccion = models.ForeignKey(
        "parametros.Seccion", on_delete=models.PROTECT, related_name="trabajadores",
        verbose_name="Sección principal",
    )
    secciones_adicionales = models.ManyToManyField(
        "parametros.Seccion", blank=True, related_name="trabajadores_adicionales", verbose_name="Otras secciones",
        help_text="Secciones extra en las que también trabaja (ve sus tickets y puede recibir asignaciones).",
    )
    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="trabajador", verbose_name="Usuario del sistema", editable=False,
    )
    rol = models.CharField(
        "Rol", max_length=10, choices=ROLES, default=OPERADOR,
        help_text="Define qué tickets ve el usuario en el frontend.",
    )
    puede_crear_tareas = models.BooleanField(
        "Rol: crear tareas diarias", default=False,
        help_text="Si se marca, ve el botón para crear tareas diarias en el tablero.",
    )
    es_admin_depto = models.BooleanField(
        "Rol: administrador del departamento", default=False,
        help_text="Puede asignar tickets (con su importancia) y reabrir tickets terminados.",
    )
    activo = models.BooleanField("Activo", default=True)

    class Meta:
        verbose_name = "Trabajador"
        verbose_name_plural = "Trabajadores"
        ordering = ["nombre"]

    @property
    def secciones_ids(self):
        """Principal + adicionales."""
        return {self.seccion_id, *self.secciones_adicionales.values_list("pk", flat=True)} if self.pk else {self.seccion_id}

    @property
    def secciones_texto(self):
        return ", ".join([str(self.seccion), *map(str, self.secciones_adicionales.all())]) if self.pk else str(self.seccion)

    @classmethod
    def en_secciones(cls, secciones):
        """Trabajadores con alguna de esas secciones (principal o adicional)."""
        return cls.objects.filter(models.Q(seccion__in=secciones) | models.Q(secciones_adicionales__in=secciones)).distinct()

    def save(self, *args, **kwargs):
        """Mantiene la cuenta de acceso: el usuario de Django se crea/actualiza solo
        (username = RUT). La contraseña llega en `self._password` (texto plano, solo
        en memoria) y se guarda únicamente como hash en el usuario."""
        self.grado = self.grado.upper()
        self.rut = self.rut.upper() if self.rut else None
        password = getattr(self, "_password", None)
        with transaction.atomic():
            if self.rut:
                User = get_user_model()
                user = self.usuario or User.objects.filter(username=self.rut).first() or User(username=self.rut)
                user.username = self.rut
                user.first_name = self.nombre[:150]
                user.is_active = self.activo
                if password:
                    user.set_password(password)
                elif user._state.adding:
                    user.set_unusable_password()
                user.save()
                self.usuario = user
            super().save(*args, **kwargs)
        self._password = None

    def __str__(self):
        return f"{self.grado} {self.nombre}"
