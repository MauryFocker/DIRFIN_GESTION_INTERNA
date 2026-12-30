from django.conf import settings
from django.db import models
from django.db.models import Q


class Notificacion(models.Model):
    """Aviso de creación o actualización de un ticket para un usuario."""

    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notificaciones")
    ticket = models.ForeignKey("tickets.Ticket", on_delete=models.CASCADE, related_name="notificaciones")
    mensaje = models.CharField(max_length=250)
    leida = models.BooleanField(default=False)
    creada_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Notificación"
        verbose_name_plural = "Notificaciones"
        ordering = ["-creada_en", "-pk"]
        indexes = [models.Index(fields=["usuario", "-creada_en"])]

    def __str__(self):
        return f"{self.usuario}: {self.mensaje}"

    @classmethod
    def avisar(cls, ticket, h):
        """Notifica a quienes ven el ticket (su sección, Jefe DAI y superusuarios),
        salvo a quien hizo el cambio."""
        from django.contrib.auth import get_user_model

        if h.estado_anterior is None:
            msg = f"Ticket {ticket.codigo} creado"
        elif h.estado_anterior_id != h.estado_nuevo_id:
            msg = f"Ticket {ticket.codigo}: {h.estado_anterior} → {h.estado_nuevo}"
        else:
            msg = f"Ticket {ticket.codigo} asignado a {h.asignado_a}" if h.asignado_a else f"Ticket {ticket.codigo} sin asignar"
        activo = Q(trabajador__activo=True)
        jefe = Q() if ticket.seccion.nombre.casefold() == "contabilidad" else Q(trabajador__rol="jefe")  # Contabilidad no se cruza con el Jefe DAI
        secciones = {ticket.seccion_id, ticket.origen.seccion_id if ticket.origen_id else ticket.seccion_id}  # el anexo también avisa a la sección de origen
        quienes = Q(is_superuser=True) | (activo & (jefe | Q(trabajador__seccion_id__in=secciones) | Q(trabajador__secciones_adicionales__in=secciones)))
        usuarios = get_user_model().objects.filter(quienes, is_active=True).exclude(pk=h.usuario_id).distinct()
        cls.objects.bulk_create([cls(usuario=u, ticket=ticket, mensaje=msg) for u in usuarios])
