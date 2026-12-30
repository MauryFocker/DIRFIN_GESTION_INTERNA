from datetime import date

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.frontend import periodos
from apps.parametros.models import CategoriaTicket, Entidad, Grado, EstadoTicket, Modulo, Seccion, Unidad
from apps.tickets.models import Ticket
from apps.trabajadores.models import RegistroAcceso, Trabajador


class PeriodosTest(TestCase):
    def test_rangos(self):
        ref = date(2026, 5, 20)  # miércoles
        self.assertEqual(periodos.rango("semanal", ref)[:2], (date(2026, 5, 18), date(2026, 5, 25)))
        self.assertEqual(periodos.rango("mensual", ref)[:2], (date(2026, 5, 1), date(2026, 6, 1)))
        self.assertEqual(periodos.rango("trimestral", ref)[:2], (date(2026, 4, 1), date(2026, 7, 1)))
        self.assertEqual(periodos.rango("semestral", ref)[:2], (date(2026, 1, 1), date(2026, 7, 1)))
        self.assertEqual(periodos.rango("anual", ref)[:2], (date(2026, 1, 1), date(2027, 1, 1)))
        self.assertEqual(periodos.rango("mensual", date(2026, 12, 3))[1], date(2027, 1, 1))


@override_settings(MEDIA_ROOT="/tmp/dai_test_media")
class FrontendBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.dev = Seccion.objects.get(nombre="Desarrollo")
        cls.bd = Seccion.objects.get(nombre="Base de Datos")
        cls.unidad = Unidad.objects.create(no_cia="101", nombre_cia="Unidad Uno")
        cls.entidad = Entidad.objects.create(no_entidad="201", nombre_entidad="Fuente Uno")
        cls.cat_dev = CategoriaTicket.objects.get(nombre="Actualización de Programa")
        cls.cat_bd = CategoriaTicket.objects.get(nombre="Creación Usuario SAFI")
        cls.cat_mod = CategoriaTicket.objects.get(nombre="Selector de Módulo")

        def usuario(rut, seccion, rol):
            t = Trabajador(rut=rut, grado="CAP", nombre=rut, seccion=seccion, rol=rol)
            t._password = "482915673"
            t.save()
            return t.usuario
        cls.u_dev = usuario("111111111", cls.dev, Trabajador.OPERADOR)
        cls.u_bd = usuario("222222222", cls.bd, Trabajador.OPERADOR)
        cls.u_jefe = usuario("333333333", cls.dev, Trabajador.JEFE)
        cls.u_sin = User.objects.create_user("444444444", password="x")
        mk = lambda cat, **k: Ticket.objects.create(unidad=cls.unidad, entidad=cls.entidad, categoria=cat, solicitante="S", descripcion="d", **k)
        cls.t_dev = mk(cls.cat_dev, nombre_programa="PRG1")
        cls.t_bd = mk(cls.cat_bd)


class FrontendTest(FrontendBase):
    def ids(self, user):
        self.client.force_login(user)
        r = self.client.get(reverse("frontend:bandeja"))
        self.assertEqual(r.status_code, 200)
        return {t.pk for t in r.context["page"]}

    def test_aislamiento_por_seccion(self):
        self.assertEqual(self.ids(self.u_dev), {self.t_dev.pk})
        self.assertEqual(self.ids(self.u_bd), {self.t_bd.pk})
        self.assertEqual(self.ids(self.u_jefe), {self.t_dev.pk, self.t_bd.pk})

    def test_detalle_de_otra_seccion_da_404(self):
        self.client.force_login(self.u_dev)
        self.assertEqual(self.client.get(reverse("frontend:detalle", args=[self.t_bd.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("frontend:detalle", args=[self.t_dev.pk])).status_code, 200)

    def test_requiere_login_y_seccion(self):
        self.assertEqual(self.client.get(reverse("frontend:bandeja")).status_code, 302)
        self.client.force_login(self.u_sin)
        self.assertEqual(self.client.get(reverse("frontend:bandeja")).status_code, 403)

    def test_crear_ticket_con_adjunto(self):
        self.client.force_login(self.u_dev)
        datos = dict(unidad=self.unidad.pk, entidad=self.entidad.pk, categoria=self.cat_dev.pk, nombre_programa="ABC123",
                     solicitante="Juan", grado_solicitante=Grado.objects.get(abreviacion="CBO").pk, descripcion="Algo", observacion="Obs",
                     archivos=[SimpleUploadedFile("a.pdf", b"%PDF-1.4"), SimpleUploadedFile("b.png", b"x")])
        r = self.client.post(reverse("frontend:nuevo"), datos)
        t = Ticket.objects.get(solicitante="Juan")
        self.assertRedirects(r, reverse("frontend:detalle", args=[t.pk]))
        self.assertEqual(t.adjuntos.count(), 2)
        self.assertEqual(t.historial.count(), 1)
        self.assertEqual(t.seccion, self.dev)

    def test_no_crea_en_categoria_de_otra_seccion_ni_sin_datos_extra(self):
        self.client.force_login(self.u_dev)
        base = dict(unidad=self.unidad.pk, entidad=self.entidad.pk, solicitante="X", grado_solicitante=Grado.objects.get(abreviacion="CBO").pk, descripcion="d")
        r = self.client.post(reverse("frontend:nuevo"), {**base, "categoria": self.cat_bd.pk})
        self.assertEqual(r.status_code, 200)  # categoría inválida para su sección
        r = self.client.post(reverse("frontend:nuevo"), {**base, "categoria": self.cat_mod.pk})
        self.assertContains(r, "requiere seleccionar un módulo")
        r = self.client.post(reverse("frontend:nuevo"), {**base, "categoria": self.cat_dev.pk, "nombre_programa": "mal nombre!"})
        self.assertContains(r, "alfanumérico")
        self.assertFalse(Ticket.objects.filter(solicitante="X").exists())

    def test_graficas_y_filtros(self):
        self.client.force_login(self.u_jefe)
        r = self.client.get(reverse("frontend:graficas"))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.context["datos"]["total"], 2)
        r = self.client.get(reverse("frontend:graficas"), {"seccion": self.bd.pk})
        self.assertEqual(r.context["datos"]["total"], 1)
        self.client.force_login(self.u_dev)
        r = self.client.get(reverse("frontend:graficas"), {"seccion": self.bd.pk})  # no puede forzar otra sección
        self.assertEqual(r.context["datos"]["total"], 1)
        self.assertEqual(r.context["datos"]["por_seccion"][0]["etiqueta"], "Desarrollo")

    def test_pdf(self):
        hoy = date.today().isoformat()
        base = {"tipo": "mensual", "referencia": hoy, "incluir": [c for c, _ in __import__("apps.frontend.forms", fromlist=["x"]).ReporteForm.CONTENIDOS]}
        self.client.force_login(self.u_jefe)
        r = self.client.get(reverse("frontend:reporte_pdf"), {**base, "alcance": "ambas"})
        self.assertEqual(r["Content-Type"], "application/pdf")
        self.assertTrue(b"".join(r.streaming_content).startswith(b"%PDF"))
        for tipo in ("semanal", "trimestral", "semestral", "anual"):
            r = self.client.get(reverse("frontend:reporte_pdf"), {**base, "tipo": tipo, "alcance": str(self.bd.pk)})
            self.assertEqual(r.status_code, 200, tipo)
        self.client.force_login(self.u_dev)
        r = self.client.get(reverse("frontend:reporte_pdf"), {**base, "alcance": str(self.bd.pk)})
        self.assertEqual(r.status_code, 400)  # un operador no puede pedir otra sección
        r = self.client.get(reverse("frontend:reporte_pdf"), {**base, "alcance": "ambas"})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.client.get(reverse("frontend:reportes")).status_code, 200)

    def test_login_y_logout(self):
        self.assertEqual(self.client.get(reverse("frontend:login")).status_code, 200)
        self.assertTrue(self.client.login(username="111111111", password="482915673"))
        r = self.client.post(reverse("frontend:logout"))
        self.assertRedirects(r, reverse("frontend:login"))


class EtiquetasCategoriaTest(FrontendBase):
    def opciones(self, user):
        self.client.force_login(user)
        r = self.client.get(reverse("frontend:nuevo"))
        return [label for _, label in r.context["form"].fields["categoria"].choices if label]

    def test_operador_ve_solo_nombre_y_su_seccion(self):
        ops = self.opciones(self.u_bd)
        self.assertIn("Creación Usuario SAFI", ops)
        self.assertFalse(any("Base de Datos -" in o for o in ops))
        self.assertNotIn("Selector de Módulo", ops)

    def test_jefe_ve_seccion_y_nombre(self):
        ops = self.opciones(self.u_jefe)
        self.assertIn("Base de Datos - Creación Usuario SAFI", ops)
        self.assertIn("Desarrollo - Selector de Módulo", ops)

    def test_etiqueta_fuente_financiamiento(self):
        self.client.force_login(self.u_dev)
        self.assertContains(self.client.get(reverse("frontend:nuevo")), "Fuente de Financiamiento")


class CuentaTest(TestCase):
    PWD = "482915673"

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user("555555555", password=cls.PWD)
        cls.url = reverse("frontend:login")

    def eventos(self, **filtros):
        return list(RegistroAcceso.objects.filter(**filtros).values_list("evento", flat=True))

    def test_login_ok_registra_ingreso_y_salida(self):
        r = self.client.post(self.url, {"username": "555555555", "password": self.PWD})
        self.assertRedirects(r, reverse("frontend:bandeja"), fetch_redirect_response=False)
        self.client.post(reverse("frontend:logout"))
        self.assertEqual(self.eventos(usuario=self.user), ["logout", "login"])  # más reciente primero
        self.assertIsNotNone(RegistroAcceso.objects.filter(evento="login").first().ip)

    def test_rut_y_clave_invalidos(self):
        for rut in ("1234", "12345678a", "1234567890"):
            r = self.client.post(self.url, {"username": rut, "password": self.PWD})
            self.assertContains(r, "9 caracteres")
        r = self.client.post(self.url, {"username": "555555555", "password": "000000000"})
        self.assertContains(r, "RUT o contraseña incorrectos")
        self.assertEqual(self.eventos(evento="login_fallido"), ["login_fallido"])

    def test_bloqueo_tras_5_intentos(self):
        for _ in range(5):
            self.client.post(self.url, {"username": "555555555", "password": "000000000"})
        r = self.client.post(self.url, {"username": "555555555", "password": self.PWD})  # aun con la clave correcta
        self.assertContains(r, "Demasiados intentos")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_login_redirige_si_no_autenticado(self):
        r = self.client.get(reverse("frontend:bandeja"))
        self.assertRedirects(r, f"{self.url}?next=/", fetch_redirect_response=False)

    def test_cambio_de_password(self):
        self.client.force_login(self.user)
        url = reverse("frontend:cambiar_password")
        malos = ["12345678", "1234567890", "abcdefghi", "111111111", "123456789"]
        for nuevo in malos:
            r = self.client.post(url, {"old_password": self.PWD, "new_password1": nuevo, "new_password2": nuevo})
            self.assertEqual(r.status_code, 200, nuevo)
        r = self.client.post(url, {"old_password": "000000000", "new_password1": "719384526", "new_password2": "719384526"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.eventos(evento="cambio_password"), [])
        r = self.client.post(url, {"old_password": self.PWD, "new_password1": "719384526", "new_password2": "719384526"})
        self.assertRedirects(r, reverse("frontend:cuenta"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("719384526"))
        self.assertEqual(self.eventos(evento="cambio_password"), ["cambio_password"])
        self.assertEqual(self.client.get(reverse("frontend:cuenta")).status_code, 200)  # sigue logueado

    def test_cambio_desde_admin_o_shell_tambien_se_registra(self):
        self.user.set_password("719384526")
        self.user.save()
        self.assertEqual(self.eventos(evento="cambio_password"), ["cambio_password"])
        self.user.first_name = "X"
        self.user.save()  # sin cambio de clave: no registra
        self.assertEqual(len(self.eventos(evento="cambio_password")), 1)

    def test_trabajador_crea_su_usuario_con_rut_y_clave(self):
        sec = Seccion.objects.first()
        t = Trabajador(rut="666666666", grado="cap", nombre="Ana", seccion=sec)
        t._password = "719384526"
        t.save()
        self.assertEqual(t.usuario.username, "666666666")
        self.assertTrue(t.usuario.check_password("719384526"))
        self.assertTrue(self.client.login(username="666666666", password="719384526"))
        # editar sin clave no la cambia; con clave nueva sí; desactivar bloquea el ingreso
        t.nombre = "Ana M"
        t.save()
        t.usuario.refresh_from_db()
        self.assertTrue(t.usuario.check_password("719384526"))
        t._password = "358172694"
        t.save()
        t.usuario.refresh_from_db()
        self.assertTrue(t.usuario.check_password("358172694"))
        self.assertEqual(RegistroAcceso.objects.filter(evento="cambio_password", rut_ingresado="666666666").count(), 1)
        t.activo = False
        t.save()
        self.client.logout()
        self.assertFalse(self.client.login(username="666666666", password="358172694"))

    def test_trabajador_adopta_usuario_existente_y_cambia_rut(self):
        sec = Seccion.objects.first()
        t = Trabajador(rut="555555555", grado="CAP", nombre="Ya existía", seccion=sec)  # CuentaTest ya creó ese usuario
        t.save()
        self.assertEqual(t.usuario_id, self.user.pk)
        self.assertTrue(self.user.check_password(self.PWD))  # sin clave nueva no se toca
        t.rut = "777777777"
        t.save()
        self.user.refresh_from_db()
        self.assertEqual(self.user.username, "777777777")

    def test_rut_unico_y_formato(self):
        from django.core.exceptions import ValidationError
        sec = Seccion.objects.first()
        Trabajador(rut="888888888", grado="CAP", nombre="A", seccion=sec).save()
        for rut in ("888888888", "1234", "12345678a"):
            with self.assertRaises(ValidationError):
                Trabajador(rut=rut, grado="CAP", nombre="B", seccion=sec).full_clean(exclude=["usuario"])

    def test_formulario_admin(self):
        from apps.trabajadores.admin import TrabajadorForm
        sec = Seccion.objects.first()
        base = dict(rut="999999999", grado="CAP", nombre="Z", seccion=sec.pk, rol="operador", activo=True)
        self.assertIn("password", TrabajadorForm(base).errors)                       # obligatoria al crear
        self.assertIn("password", TrabajadorForm({**base, "password": "12345"}).errors)
        self.assertTrue(TrabajadorForm({**base, "password": "719384526"}).is_valid())
        self.assertTrue(TrabajadorForm({**base, "rut": "728394615", "password": "728394615"}).is_valid())  # igual al RUT: permitido
