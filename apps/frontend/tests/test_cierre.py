from django.core.exceptions import ValidationError
from django.urls import reverse

from apps.parametros.models import CategoriaTicket, Grado, Modulo, Seccion, SubCategoria
from apps.tickets.models import Ticket
from apps.trabajadores.models import Trabajador

from .test_frontend import FrontendBase


class CierreContableTest(FrontendBase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.cierre = Seccion.objects.get(nombre="Contabilidad")
        t = Trabajador(rut="555555550", grado="CTB", nombre="Contable", seccion=cls.cierre, rol=Trabajador.CONTABLE)
        t._password = "482915673"
        t.save()
        cls.u_ctb = t.usuario
        cls.t_ctb = Ticket.objects.create(
            unidad=cls.unidad, categoria=CategoriaTicket.objects.get(nombre="Cierre Anual"), solicitante="S", descripcion="d")

    def ids(self, user, nombre):
        self.client.force_login(user)
        r = self.client.get(reverse(nombre))
        self.assertEqual(r.status_code, 200)
        return {t.pk for t in r.context["page"]}

    def test_contable_solo_ve_cierre(self):
        self.assertEqual(self.ids(self.u_ctb, "frontend:cierre_bandeja"), {self.t_ctb.pk})
        self.assertEqual(self.client.get(reverse("frontend:detalle", args=[self.t_dev.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("frontend:detalle", args=[self.t_ctb.pk])).status_code, 200)
        r = self.client.get(reverse("frontend:bandeja"))  # su inicio lo lleva a Cierre Contable
        self.assertRedirects(r, reverse("frontend:cierre_bandeja"))
        self.assertEqual(self.client.get(reverse("frontend:cierre_graficas")).status_code, 200)

    def test_dai_no_ve_cierre(self):
        for u in (self.u_dev, self.u_jefe):
            self.assertNotIn(self.t_ctb.pk, self.ids(u, "frontend:bandeja"))
            self.client.force_login(u)
            self.assertEqual(self.client.get(reverse("frontend:cierre_bandeja")).status_code, 403)
            self.assertEqual(self.client.get(reverse("frontend:detalle", args=[self.t_ctb.pk])).status_code, 404)

    def test_contable_crea_ticket_de_cierre(self):
        self.client.force_login(self.u_ctb)
        cat = CategoriaTicket.objects.get(nombre="Cierre Mensual")
        r = self.client.post(reverse("frontend:cierre_nuevo"), {"unidad": self.unidad.pk, "categoria": cat.pk, "grado_solicitante": Grado.objects.get(abreviacion="CBO").pk, "solicitante": "X", "descripcion": "d"})
        self.assertEqual(r.status_code, 200)  # falta sub-categoría y módulo
        self.assertIn("subcategoria", r.context["form"].errors)
        self.assertIn("modulo", r.context["form"].errors)
        sub = SubCategoria.objects.get(nombre="Error de grabado")
        r = self.client.post(reverse("frontend:cierre_nuevo"), {"unidad": self.unidad.pk, "categoria": cat.pk, "subcategoria": sub.pk, "modulo": Modulo.objects.create(nombre="Contabilidad General").pk, "grado_solicitante": Grado.objects.get(abreviacion="CBO").pk, "solicitante": "X", "descripcion": "d"})
        self.assertEqual(r.status_code, 302)
        t = Ticket.objects.get(categoria=cat)
        self.assertEqual((t.seccion, t.subcategoria), (self.cierre, sub))
        etiquetas = {x["etiqueta"] for x in self.client.get(reverse("frontend:cierre_graficas")).context["datos"]["por_subcategoria"]}
        self.assertEqual(etiquetas, {"Error de grabado", "Sin sub-categoría"})

    def test_varias_secciones(self):
        t = Trabajador(rut="555555553", grado="CAP", nombre="Mixto", seccion=self.dev)
        t._password = "482915673"
        t.save()
        t.secciones_adicionales.add(self.cierre)
        self.client.force_login(t.usuario)
        self.assertEqual(self.ids(t.usuario, "frontend:bandeja"), {self.t_dev.pk})
        self.assertEqual(self.ids(t.usuario, "frontend:cierre_bandeja"), {self.t_ctb.pk})
        self.assertIn(t, Trabajador.en_secciones([self.cierre]))


class NumeracionYAnexosTest(FrontendBase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.cierre = Seccion.objects.get(nombre="Contabilidad")
        t = Trabajador(rut="555555554", grado="CTB", nombre="Contable", seccion=cls.cierre, rol=Trabajador.CONTABLE, es_admin_depto=True)
        t._password = "482915673"
        t.save()
        cls.ctb = t
        cls.cat_cierre = CategoriaTicket.objects.get(nombre="Cierre Anual")
        cls.cat_bd2 = CategoriaTicket.objects.get(nombre="Creación Usuario SAFI")
        cls.mod = Modulo.objects.create(nombre="Mod X")

    def nuevo_ct(self):
        return Ticket.objects.create(unidad=self.unidad, categoria=self.cat_cierre, modulo=self.mod, solicitante="S", descripcion="d")

    def test_codigo_por_seccion(self):
        a, b = self.nuevo_ct(), self.nuevo_ct()
        self.assertEqual((a.codigo, b.codigo), (f"CT-{a.numero:03d}", f"CT-{a.numero + 1:03d}"))
        self.assertTrue(self.t_dev.codigo.startswith("DS-") and self.t_bd.codigo.startswith("BD-"))

    def test_anexar_y_trazabilidad(self):
        origen = self.nuevo_ct()
        self.client.force_login(self.ctb.usuario)
        r = self.client.post(reverse("frontend:anexar", args=[origen.pk]), {"categoria": self.cat_bd2.pk, "descripcion": "Necesito permisos"})
        self.assertRedirects(r, reverse("frontend:detalle", args=[origen.pk]))
        anexo = origen.anexos.get()
        self.assertEqual((anexo.seccion, anexo.origen), (self.bd, origen))
        self.assertTrue(origen.historial.filter(observacion__contains=anexo.codigo).exists())
        # Contabilidad ve el anexo (solo lectura) y la columna "Anexado a" de su bandeja
        self.assertEqual(self.client.get(reverse("frontend:detalle", args=[anexo.pk])).status_code, 200)
        self.assertContains(self.client.get(reverse("frontend:cierre_bandeja")), anexo.codigo)
        # Base de Datos ve su anexo y el ticket de origen, sin poder operar sobre él
        self.client.force_login(self.u_bd)
        self.assertIn(anexo.pk, {t.pk for t in self.client.get(reverse("frontend:bandeja")).context["page"]})
        r = self.client.get(reverse("frontend:detalle", args=[origen.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.context["puede_anexar"] or r.context["puede_asignar"])
        self.assertEqual(self.client.post(reverse("frontend:anexar", args=[origen.pk]), {}).status_code, 404)
        # Otra sección ajena a la cadena no lo ve
        self.client.force_login(self.u_dev)
        self.assertEqual(self.client.get(reverse("frontend:detalle", args=[origen.pk])).status_code, 404)


class CrearConAsignacionTest(NumeracionYAnexosTest):
    def datos(self, **extra):
        return {"unidad": self.unidad.pk, "categoria": self.cat_bd2.pk, "grado_solicitante": Grado.objects.get(abreviacion="CBO").pk,
                "solicitante": "X", "descripcion": "d", **extra}

    def test_admin_crea_ticket_ya_asignado(self):
        adm = Trabajador(rut="666666660", grado="CAP", nombre="Adm BD", seccion=self.bd, es_admin_depto=True)
        adm._password = "482915673"; adm.save()
        self.client.force_login(adm.usuario)
        r = self.client.get(reverse("frontend:nuevo"))
        self.assertContains(r, "CREAR TICKET CON ASIGNACIÓN")
        self.client.post(reverse("frontend:nuevo"), self.datos(asignado_a=adm.pk, prioridad="alta"))
        t = Ticket.objects.get(categoria=self.cat_bd2, solicitante="X")
        self.assertEqual((t.asignado_a, t.prioridad, t.estado.tipo_estado), (adm, "alta", "asignado"))
        # un funcionario de otra sección no se puede asignar
        r = self.client.post(reverse("frontend:nuevo"), self.datos(asignado_a=self.ctb.pk))
        self.assertEqual(r.status_code, 200)
        self.assertIn("asignado_a", r.context["form"].errors)

    def test_operador_no_ve_el_panel(self):
        self.client.force_login(self.u_bd)
        r = self.client.get(reverse("frontend:nuevo"))
        self.assertNotContains(r, "CREAR TICKET CON ASIGNACIÓN")
        self.client.post(reverse("frontend:nuevo"), self.datos(asignado_a=self.ctb.pk))
        self.assertIsNone(Ticket.objects.get(categoria=self.cat_bd2, solicitante="X").asignado_a)
