from django.contrib.auth import get_user_model
from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from .models.acceso import RegistroAcceso

User = get_user_model()


def _contexto(request):
    if request is None:
        return {}
    return {"ip": request.META.get("REMOTE_ADDR") or None, "navegador": request.META.get("HTTP_USER_AGENT", "")[:200]}


@receiver(user_logged_in)
def _ingreso(sender, request, user, **kw):
    RegistroAcceso.objects.create(usuario=user, rut_ingresado=user.get_username(), evento=RegistroAcceso.LOGIN, **_contexto(request))


@receiver(user_logged_out)
def _salida(sender, request, user, **kw):
    if user is not None:
        RegistroAcceso.objects.create(usuario=user, rut_ingresado=user.get_username(), evento=RegistroAcceso.LOGOUT, **_contexto(request))


@receiver(user_login_failed)
def _fallido(sender, credentials, request=None, **kw):
    rut = str(credentials.get("username", ""))[:30]
    RegistroAcceso.objects.create(
        usuario=User.objects.filter(username=rut).first(), rut_ingresado=rut, evento=RegistroAcceso.LOGIN_FALLIDO, **_contexto(request))


@receiver(pre_save, sender=User)
def _detecta_cambio_password(sender, instance, **kw):
    """Marca el usuario si su hash de contraseña cambia (vista, admin, shell...)."""
    if instance.pk:
        anterior = User.objects.filter(pk=instance.pk).values_list("password", flat=True).first()
        instance._password_cambiada = anterior is not None and anterior != instance.password


@receiver(post_save, sender=User)
def _registra_cambio_password(sender, instance, created, **kw):
    if not created and getattr(instance, "_password_cambiada", False):
        instance._password_cambiada = False
        RegistroAcceso.objects.create(
            usuario=instance, rut_ingresado=instance.get_username(), evento=RegistroAcceso.CAMBIO_PASSWORD,
            **_contexto(getattr(instance, "_request", None)))
