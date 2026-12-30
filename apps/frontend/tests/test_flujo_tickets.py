from django.test import TestCase
from django.urls import reverse

from apps.frontend.estadisticas import resumen
from apps.parametros.models import CategoriaTicket, Entidad, Grado, EstadoTicket, Seccion, Unidad
from apps.tickets.models import HistorialTicket, Notificacion, Ticket
from apps.trabajadores.models import Trabajador


class FlujoBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.dev = Seccion.objects.get(nombre="Desarrollo")
        cls.bd = Seccion.objects.get(nombre="Base de Datos")
        cls.cat = CategoriaTicket.objects.filter(seccion=cls.dev, dato_extra="ninguno").first()
        cls.unidad = Unidad.objects.create(no_cia="991", nombre_cia="U")
        cls.entidad = Entidad.objects.create(no_entidad="991", nombre_entidad="E")

        def trab(rut, seccion, **kw):
            t = Trabajador(rut=rut, grado="CAP", nombre=rut, seccion=seccion, **kw)
            t._password = "482915673"
            t.save()
            return t
        cls.t_op = trab("111111111", cls.dev)
        cls.t_op2 = trab("112111111", cls.dev)
        cls.t_adm = trab("222222222", cls.dev, es_admin_depto=True)
        cls.t_bd = trab("333333333", cls.bd)

    def login(self, t):
        self.client.force_login(t.usuario)

    def datos(self, **extra):
        return {"unidad": self.unidad.pk, "entidad": self.entidad.pk, "categoria": self.cat.pk,
                "grado_solicitante": Grado.objects.get(abreviacion="CBO").pk, "solicitante": "X", "descripcion": "d", **extra}

    def ticket(self):
        self.login(self.t_op)
        self.client.post(reverse("frontend:nuevo"), self.datos())
        return Ticket.objects.latest("pk")


class FlujoTicketsTest(FlujoBase):
    def test_crear_normal_queda_creado(self):
        t = self.ticket()
        self.assertEqual(t.estado.tipo_estado, "creado")

    def test_crear_finalizado(self):
        self.login(self.t_op)
        self.client.post(reverse("frontend:nuevo"), self.datos(finalizado="on"))
        t = Ticket.objects.latest("pk")
        self.assertEqual(t.estado.tipo_estado, "terminado")
        self.assertEqual(t.asignado_a, self.t_op)

    def test_asignar_solo_admin(self):
        t = self.ticket()
        post = {"asignado_a": self.t_op2.pk, "prioridad": "alta"}
        self.assertEqual(self.client.post(reverse("frontend:asignar", args=[t.pk]), post).status_code, 403)
        self.login(self.t_adm)
        self.client.post(reverse("frontend:asignar", args=[t.pk]), post)
        t.refresh_from_db()
        self.assertEqual((t.estado.tipo_estado, t.asignado_a, t.prioridad), ("asignado", self.t_op2, "alta"))

    def test_admin_de_otra_seccion_no_alcanza(self):
        t = self.ticket()
        adm_bd = Trabajador(rut="444444444", grado="CAP", nombre="x", seccion=self.bd, es_admin_depto=True)
        adm_bd._password = "482915673"
        adm_bd.save()
        self.login(adm_bd)
        r = self.client.post(reverse("frontend:asignar", args=[t.pk]), {"asignado_a": self.t_bd.pk, "prioridad": "alta"})
        self.assertEqual(r.status_code, 404)

    def test_reabrir(self):
        self.login(self.t_op)
        self.client.post(reverse("frontend:nuevo"), self.datos(finalizado="on"))
        t = Ticket.objects.latest("pk")
        url = reverse("frontend:reabrir", args=[t.pk])
        self.assertEqual(self.client.post(url, {"observacion": "falla"}).status_code, 403)
        self.login(self.t_adm)
        self.client.post(url, {"observacion": ""})  # sin motivo: no reabre
        t.refresh_from_db()
        self.assertEqual(t.estado.tipo_estado, "terminado")
        self.client.post(url, {"observacion": "volvió a fallar"})
        t.refresh_from_db()
        self.assertEqual(t.estado.tipo_estado, "reabierto")
        self.assertEqual(t.historial.last().observacion, "volvió a fallar")
        self.assertEqual(self.client.post(url, {"observacion": "otra"}).status_code, 302)  # ya no está terminado
        self.assertEqual(t.historial.filter(estado_nuevo__tipo_estado="reabierto").count(), 1)
        r = resumen(Ticket.objects.all(), *[__import__("datetime").date(2000, 1, 1)] * 2)
        self.assertEqual((r["reabiertos"], r["reaperturas"]), (1, 1))

    def test_notificaciones(self):
        t = self.ticket()  # creado por t_op: avisa a su sección (no a él) y a otros con acceso
        destinos = set(Notificacion.objects.filter(ticket=t).values_list("usuario_id", flat=True))
        self.assertEqual(destinos, {self.t_op2.usuario_id, self.t_adm.usuario_id})  # no BD, no el autor
        self.login(self.t_op2)
        self.assertEqual(self.client.get(reverse("frontend:notif_contador")).json()["no_leidas"], 1)
        self.assertContains(self.client.get(reverse("frontend:notif_panel")), f"Ticket {t.codigo} creado")
        self.client.post(reverse("frontend:notif_leer"))
        self.assertEqual(self.client.get(reverse("frontend:notif_contador")).json()["no_leidas"], 0)
        self.assertEqual(self.client.get(reverse("frontend:notificaciones")).status_code, 200)

    def test_cambio_estado_notifica_y_panel_limita_10(self):
        t = self.ticket()
        self.login(self.t_adm)
        self.client.post(reverse("frontend:asignar", args=[t.pk]), {"asignado_a": self.t_op2.pk, "prioridad": "baja"})
        self.assertTrue(Notificacion.objects.filter(usuario=self.t_op2.usuario, mensaje__contains="Creado → Asignado").exists())
        for _ in range(12):
            Notificacion.objects.create(usuario=self.t_adm.usuario, ticket=t, mensaje="x")
        self.assertContains(self.client.get(reverse("frontend:notif_panel")), 'class="notif-item', count=10)

    def test_detalle_muestra_botones_por_rol(self):
        t = self.ticket()
        self.assertNotContains(self.client.get(reverse("frontend:detalle", args=[t.pk])), "m-asignar")
        self.login(self.t_adm)
        self.assertContains(self.client.get(reverse("frontend:detalle", args=[t.pk])), "m-asignar")


class RutConKTest(TestCase):
    def test_rut_y_password_con_k(self):
        from django.contrib.auth import authenticate
        from django.core.exceptions import ValidationError
        from apps.trabajadores.validators import NueveDigitosValidator
        t = Trabajador(rut="12345678k", grado="CAP", nombre="K", seccion=Seccion.objects.first())
        t._password = "12345678K"
        t.full_clean(exclude=["usuario"])
        t.save()
        self.assertEqual(t.rut, "12345678K")
        self.assertEqual(t.usuario.username, "12345678K")
        r = self.client.post(reverse("frontend:login"), {"username": "12345678k", "password": "12345678k"})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(authenticate(username="12345678K", password="12345678K"))
        for malo in ("1234567KK", "K12345678", "12345678", "kkkkkkkkk"):
            with self.assertRaises(ValidationError):
                NueveDigitosValidator().validate(malo)


class SinFuenteTest(FlujoBase):
    def test_crear_sin_fuente_de_financiamiento(self):
        for t in (self.t_op, self.t_bd):  # Desarrollo y Base de Datos
            self.login(t)
            cat = CategoriaTicket.objects.filter(seccion=t.seccion, dato_extra="ninguno").first()
            datos = {**self.datos(), "categoria": cat.pk}
            datos.pop("entidad")
            r = self.client.post(reverse("frontend:nuevo"), datos)
            self.assertEqual(r.status_code, 302)
            ticket = Ticket.objects.latest("pk")
            self.assertIsNone(ticket.entidad)
            self.assertEqual(self.client.get(reverse("frontend:detalle", args=[ticket.pk])).status_code, 200)
        self.login(self.t_adm)
        self.assertEqual(self.client.get(reverse("frontend:bandeja")).status_code, 200)
        self.assertEqual(self.client.get(reverse("frontend:graficas")).status_code, 200)
