"""Alcance de datos por rol: cada usuario solo ve los tickets de su sección,
salvo Jefe DAI / superusuario, que ven ambas."""
from django.core.exceptions import ObjectDoesNotExist

from apps.parametros.models import Seccion
from apps.tickets.models import Ticket
from apps.trabajadores.models import Trabajador


def perfil(user):
    """Trabajador activo asociado al usuario, o None."""
    if not user.is_authenticated:
        return None
    try:
        t = user.trabajador
    except ObjectDoesNotExist:
        return None
    return t if t.activo else None


def es_global(user):
    p = perfil(user)
    return user.is_superuser or (p is not None and p.rol == Trabajador.JEFE)


def puede_crear_tareas(user):
    p = perfil(user)
    return user.is_superuser or (p is not None and p.puede_crear_tareas)


def puede_administrar_tickets(user):
    """Rol administrador del departamento: asigna y reabre tickets."""
    p = perfil(user)
    return user.is_superuser or (p is not None and p.es_admin_depto)


def puede_editar_tareas(user):
    """Administrador del departamento (o superusuario): edita las tareas diarias de su alcance."""
    return puede_administrar_tickets(user)


CIERRE = "Contabilidad"


def puede_cierre(user):
    """Quien tiene la sección Contabilidad (principal o adicional) y el superusuario acceden a Cierre Contable."""
    p = perfil(user)
    return user.is_superuser or (p is not None and Seccion.objects.filter(nombre__iexact=CIERRE, pk__in=p.secciones_ids).exists())


def secciones_permitidas(user, cierre=False):
    """Secciones DAI del usuario; con cierre=True, la sección Cierre Contable (aparte, sin cruzarse)."""
    if cierre:
        return Seccion.objects.filter(nombre__iexact=CIERRE, activa=True) if puede_cierre(user) else Seccion.objects.none()
    dai = Seccion.objects.filter(activa=True).exclude(nombre__iexact=CIERRE)
    if es_global(user):
        return dai
    p = perfil(user)
    return dai.filter(pk__in=p.secciones_ids) if p else Seccion.objects.none()


def tickets_permitidos(user, cierre=False):
    return Ticket.objects.filter(seccion__in=secciones_permitidas(user, cierre))


def tickets_accesibles(user):
    """DAI + Cierre Contable según el rol: para detalle y acciones sobre un ticket concreto."""
    return tickets_permitidos(user) | tickets_permitidos(user, cierre=True)
