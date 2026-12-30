import json
from datetime import date, timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.parametros.models import EstadoTarea, Seccion
from apps.tareas.models import EjecucionTarea, HorarioTarea, Tarea
from apps.tareas.services import asegurar_ejecuciones
from apps.trabajadores.models import Trabajador


class TareasBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.dev = Seccion.objects.get(nombre="Desarrollo")
        cls.bd = Seccion.objects.get(nombre="Base de Datos")
        cls.est = {e.tipo_estado: e for e in EstadoTarea.objects.all()}

        def usuario(rut, seccion, rol=Trabajador.OPERADOR, crea=False):
            t = Trabajador(rut=rut, grado="CAP", nombre=rut, seccion=seccion, rol=rol, puede_crear_tareas=crea)
            t._password = "482915673"
            t.save()
            return t.usuario
        cls.u_dev = usuario("111111111", cls.dev)
        cls.u_dev_crea = usuario("112111111", cls.dev, crea=True)
        cls.u_bd = usuario("222222222", cls.bd)
        cls.u_jefe = usuario("333333333", cls.dev, rol=Trabajador.JEFE)
        cls.t_dev = Tarea.objects.create(titulo="Respaldo diario", seccion=cls.dev, prioridad="alta")
        cls.t_bd = Tarea.objects.create(titulo="Revisar logs", seccion=cls.bd)
        cls.hoy = timezone.localdate()


class TareasTest(TareasBase):
    def test_estados_sembrados(self):
        self.assertEqual(list(self.est), ["pendiente", "en_curso", "en_revision", "bloqueada", "completada"])

    def test_generacion_idempotente(self):
        self.assertEqual(asegurar_ejecuciones(), 2)
        self.assertEqual(asegurar_ejecuciones(), 0)
        self.assertEqual(EjecucionTarea.objects.filter(fecha=self.hoy).count(), 2)
        self.assertTrue(all(e.estado.tipo_estado == "pendiente" for e in EjecucionTarea.objects.all()))

    def test_reinicio_al_dia_siguiente_conserva_historial(self):
        asegurar_ejecuciones()
        ej = EjecucionTarea.objects.get(tarea=self.t_dev, fecha=self.hoy)
        ej.mover(self.est["completada"], self.u_dev)
        manana = self.hoy + timedelta(days=1)
        asegurar_ejecuciones(manana)
        nueva = EjecucionTarea.objects.get(tarea=self.t_dev, fecha=manana)
        self.assertEqual(nueva.estado.tipo_estado, "pendiente")         # la tarjeta se reinicia
        ej.refresh_from_db()
        self.assertEqual(ej.estado.tipo_estado, "completada")           # y el día anterior queda intacto
        self.assertIsNotNone(ej.completada_en)
        self.assertEqual(Tarea.objects.count(), 2)                      # la tarjeta (tarea) nunca desaparece

    def test_tarea_inactiva_no_genera_pero_conserva_historial(self):
        asegurar_ejecuciones()
        self.t_bd.activa = False
        self.t_bd.save()
        asegurar_ejecuciones(self.hoy + timedelta(days=1))
        self.assertEqual(EjecucionTarea.objects.filter(tarea=self.t_bd).count(), 1)

    def test_tablero_aislado_por_seccion(self):
        self.client.force_login(self.u_dev)
        r = self.client.get(reverse("frontend:tablero"))
        titulos = [t.tarea.titulo for c in r.context["columnas"] for t in c["tarjetas"]]
        self.assertEqual(titulos, ["Respaldo diario"])
        self.client.force_login(self.u_jefe)
        r = self.client.get(reverse("frontend:tablero"))
        self.assertEqual(r.context["total"], 2)
        r = self.client.get(reverse("frontend:tablero"), {"seccion": self.bd.pk})
        self.assertEqual(r.context["total"], 1)

    def test_boton_crear_solo_con_el_rol(self):
        url = reverse("frontend:tablero")
        self.client.force_login(self.u_dev)
        self.assertNotContains(self.client.get(url), "Nueva tarea diaria")
        self.assertEqual(self.client.get(reverse("frontend:tarea_nueva")).status_code, 403)
        self.client.force_login(self.u_dev_crea)
        self.assertContains(self.client.get(url), "Nueva tarea diaria")
        self.assertEqual(self.client.get(reverse("frontend:tarea_nueva")).status_code, 200)

    def test_crear_tarea_con_rol(self):
        self.client.force_login(self.u_dev_crea)
        r = self.client.post(reverse("frontend:tarea_nueva"), {"titulo": "Nueva diaria", "seccion": self.dev.pk, "prioridad": "media"})
        self.assertRedirects(r, reverse("frontend:tablero"))
        t = Tarea.objects.get(titulo="Nueva diaria")
        self.assertEqual(t.creada_por, self.u_dev_crea)
        self.assertTrue(EjecucionTarea.objects.filter(tarea=t, fecha=self.hoy).exists())  # aparece hoy mismo
        # no puede crear en una sección ajena
        r = self.client.post(reverse("frontend:tarea_nueva"), {"titulo": "X", "seccion": self.bd.pk, "prioridad": "media"})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Tarea.objects.filter(titulo="X").exists())

    def mover(self, ej, estado, **extra):
        return self.client.post(reverse("frontend:ejecucion_mover", args=[ej.pk]), json.dumps({"estado": estado.pk, **extra}), content_type="application/json")

    def test_mover_tarjeta_registra_trazabilidad(self):
        asegurar_ejecuciones()
        ej = EjecucionTarea.objects.get(tarea=self.t_dev, fecha=self.hoy)
        self.client.force_login(self.u_dev)
        self.assertEqual(self.mover(ej, self.est["en_curso"]).status_code, 200)
        self.assertEqual(self.mover(ej, self.est["bloqueada"]).status_code, 400)      # exige motivo
        self.assertEqual(self.mover(ej, self.est["bloqueada"], observacion="Sin acceso al servidor").status_code, 200)
        self.assertEqual(self.mover(ej, self.est["completada"]).status_code, 200)
        ej.refresh_from_db()
        self.assertEqual(ej.estado.tipo_estado, "completada")
        movs = list(ej.movimientos.values_list("estado_nuevo__tipo_estado", "usuario__username", "observacion"))
        self.assertEqual(movs, [("en_curso", "111111111", ""), ("bloqueada", "111111111", "Sin acceso al servidor"), ("completada", "111111111", "")])
        d = self.client.get(reverse("frontend:ejecucion_detalle", args=[ej.pk])).json()
        self.assertEqual(len(d["movimientos"]), 3)
        self.mover(ej, self.est["en_revision"])   # sale de completada: se limpia la hora
        ej.refresh_from_db()
        self.assertIsNone(ej.completada_en)

    def test_no_mueve_tarjetas_ajenas_ni_de_dias_pasados(self):
        asegurar_ejecuciones()
        ajena = EjecucionTarea.objects.get(tarea=self.t_bd, fecha=self.hoy)
        self.client.force_login(self.u_dev)
        self.assertEqual(self.mover(ajena, self.est["en_curso"]).status_code, 404)
        self.assertEqual(self.client.get(reverse("frontend:ejecucion_detalle", args=[ajena.pk])).status_code, 404)
        ayer = EjecucionTarea.objects.create(tarea=self.t_dev, fecha=self.hoy - timedelta(days=1), estado=self.est["pendiente"])
        self.assertEqual(self.mover(ayer, self.est["completada"]).status_code, 409)

    def test_tablero_de_dia_pasado_es_solo_lectura_y_historial(self):
        ayer = self.hoy - timedelta(days=1)
        EjecucionTarea.objects.create(tarea=self.t_dev, fecha=ayer, estado=self.est["completada"])
        self.client.force_login(self.u_dev)
        r = self.client.get(reverse("frontend:tablero"), {"fecha": ayer.isoformat()})
        self.assertFalse(r.context["editable"])
        self.assertEqual(r.context["hechas"], 1)
        self.assertEqual(EjecucionTarea.objects.filter(fecha=ayer).count(), 1)   # no genera tarjetas en días pasados
        r = self.client.get(reverse("frontend:tablero"), {"fecha": (self.hoy + timedelta(days=5)).isoformat()})
        self.assertEqual(r.context["fecha"], self.hoy)                           # no hay tablero del futuro
        r = self.client.get(reverse("frontend:tareas_historial"))
        self.assertEqual(r.status_code, 200)
        dias = {d["fecha"]: d for d in r.context["page"]}
        self.assertEqual(dias[ayer]["pct"], 100)
        self.assertEqual(dias[self.hoy]["pct"], 0)


class HorariosYResponsablesTest(TareasBase):
    """Revisiones por horario y responsables principal/secundario."""

    def test_revisiones_se_crean_por_horario_y_no_duplican(self):
        for h in ("08:00", "12:00", "16:00"):
            HorarioTarea.objects.create(tarea=self.t_dev, hora=h)
        asegurar_ejecuciones()
        asegurar_ejecuciones()
        ej = EjecucionTarea.objects.get(tarea=self.t_dev, fecha=self.hoy)
        self.assertEqual([r.hora.strftime("%H:%M") for r in ej.revisiones.all()], ["08:00", "12:00", "16:00"])

    def test_marcar_registra_momento_y_exige_la_hora(self):
        ahora = timezone.localtime()
        pasada = (ahora - timedelta(minutes=1)).time().replace(microsecond=0)
        futura = (ahora + timedelta(hours=1)).time().replace(microsecond=0)
        if ahora.hour >= 23:
            self.skipTest("sin margen para una hora futura")
        HorarioTarea.objects.create(tarea=self.t_dev, hora=pasada)
        HorarioTarea.objects.create(tarea=self.t_dev, hora=futura)
        asegurar_ejecuciones()
        ej = EjecucionTarea.objects.get(tarea=self.t_dev, fecha=self.hoy)
        r_pasada, r_futura = ej.revisiones.order_by("hora")
        self.client.force_login(self.u_dev)
        r = self.client.post(reverse("frontend:revision_marcar", args=[r_pasada.pk]))
        self.assertEqual(r.status_code, 200)
        r_pasada.refresh_from_db()
        self.assertEqual(r_pasada.usuario, self.u_dev)
        self.assertIsNotNone(r_pasada.realizada_en)
        self.assertEqual(self.client.post(reverse("frontend:revision_marcar", args=[r_futura.pk])).status_code, 409)
        self.client.force_login(self.u_bd)  # otra sección: no la ve
        self.assertEqual(self.client.post(reverse("frontend:revision_marcar", args=[r_pasada.pk])).status_code, 404)

    def test_quitar_horario_no_borra_revision_marcada(self):
        h1 = HorarioTarea.objects.create(tarea=self.t_dev, hora="08:00")
        HorarioTarea.objects.create(tarea=self.t_dev, hora="09:00")
        asegurar_ejecuciones()
        ej = EjecucionTarea.objects.get(tarea=self.t_dev, fecha=self.hoy)
        ej.revisiones.filter(hora="08:00").update(realizada_en=timezone.now())
        h1.delete()
        HorarioTarea.objects.filter(hora="09:00").delete()
        asegurar_ejecuciones()
        self.assertEqual([r.hora.strftime("%H:%M") for r in ej.revisiones.all()], ["08:00"])

    def test_responsables_persisten_y_cambio_rige_desde_hoy(self):
        self.t_dev.responsable_principal = self.u_dev.trabajador
        self.t_dev.responsable_secundario = self.u_dev_crea.trabajador
        self.t_dev.save()
        ayer = self.hoy - timedelta(days=1)
        EjecucionTarea.objects.create(  # un día anterior ya generado, con los responsables de entonces
            tarea=self.t_dev, fecha=ayer, estado=self.est["pendiente"],
            responsable_principal=self.u_dev.trabajador, responsable_secundario=self.u_dev_crea.trabajador)
        asegurar_ejecuciones()
        asegurar_ejecuciones(self.hoy + timedelta(days=1))
        for dias in (-1, 0, 1):
            ej = EjecucionTarea.objects.get(tarea=self.t_dev, fecha=self.hoy + timedelta(days=dias))
            self.assertEqual((ej.responsable_principal, ej.responsable_secundario), (self.u_dev.trabajador, self.u_dev_crea.trabajador))
        self.t_dev.responsable_principal = self.u_dev_crea.trabajador
        self.t_dev.responsable_secundario = None
        self.t_dev.save()
        ayer_ej, hoy_ej = (EjecucionTarea.objects.get(tarea=self.t_dev, fecha=f) for f in (ayer, self.hoy))
        self.assertEqual(ayer_ej.responsable_principal, self.u_dev.trabajador)
        self.assertEqual((hoy_ej.responsable_principal, hoy_ej.responsable_secundario), (self.u_dev_crea.trabajador, None))

    def test_responsables_validaciones(self):
        from django.core.exceptions import ValidationError
        t = self.u_dev.trabajador
        for kw in ({"responsable_secundario": t}, {"responsable_principal": t, "responsable_secundario": t},
                   {"responsable_principal": self.u_bd.trabajador}):
            with self.assertRaises(ValidationError):
                Tarea(titulo="x", seccion=self.dev, **kw).clean()

    def test_formulario_crea_tarea_con_horarios_y_periodo(self):
        self.client.force_login(self.u_dev_crea)
        r = self.client.post(reverse("frontend:tarea_nueva"), {
            "titulo": "Revisar estatus", "seccion": self.dev.pk, "prioridad": "alta",
            "responsable_principal": self.u_dev.trabajador.pk, "responsable_secundario": self.u_dev_crea.trabajador.pk,
            "horarios": "07:30, 18:00", "rev_desde": "09:00", "rev_hasta": "15:00", "rev_cada": "180"})
        self.assertEqual(r.status_code, 302, getattr(r, "context", None) and r.context["form"].errors)
        t = Tarea.objects.get(titulo="Revisar estatus")
        self.assertEqual([h.hora.strftime("%H:%M") for h in t.horarios.all()], ["07:30", "09:00", "12:00", "15:00", "18:00"])
        ej = EjecucionTarea.objects.get(tarea=t, fecha=self.hoy)
        self.assertEqual(ej.revisiones.count(), 5)
        self.assertEqual(self.client.get(reverse("frontend:tablero")).status_code, 200)
        self.assertEqual(self.client.get(reverse("frontend:ejecucion_detalle", args=[ej.pk])).json()["revisiones"][0]["hora"], "07:30")

    def test_formulario_hora_invalida(self):
        self.client.force_login(self.u_dev_crea)
        r = self.client.post(reverse("frontend:tarea_nueva"), {"titulo": "x", "seccion": self.dev.pk, "prioridad": "alta", "horarios": "25:99"})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Tarea.objects.filter(titulo="x").exists())


class EditarTareaTest(TareasBase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        t = Trabajador(rut="555555555", grado="CAP", nombre="Adm", seccion=cls.dev, es_admin_depto=True)
        t._password = "482915673"
        t.save()
        cls.u_adm = t.usuario
        HorarioTarea.objects.create(tarea=cls.t_dev, hora="08:00")
        HorarioTarea.objects.create(tarea=cls.t_dev, hora="12:00")

    def datos(self, **kw):
        return {"titulo": "Respaldo nocturno", "seccion": self.dev.pk, "prioridad": "baja", "horarios": "08:00, 18:00",
                "responsable_principal": self.u_dev.trabajador.pk, "responsable_secundario": "", "activa": "on", **kw}

    def test_solo_administrador_edita(self):
        url = reverse("frontend:tarea_editar", args=[self.t_dev.pk])
        for u in (self.u_dev, self.u_dev_crea):  # operador, incluso con rol de crear tareas
            self.client.force_login(u)
            self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(self.u_adm)
        r = self.client.get(url)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "08:00, 12:00")
        self.client.force_login(self.u_bd)
        self.assertEqual(self.client.get(url).status_code, 403)

    def test_admin_de_otra_seccion_no_alcanza(self):
        t = Trabajador(rut="666666666", grado="CAP", nombre="AdmBD", seccion=self.bd, es_admin_depto=True)
        t._password = "482915673"
        t.save()
        self.client.force_login(t.usuario)
        self.assertEqual(self.client.get(reverse("frontend:tarea_editar", args=[self.t_dev.pk])).status_code, 404)

    def test_editar_aplica_cambios_a_hoy(self):
        asegurar_ejecuciones()
        ej = EjecucionTarea.objects.get(tarea=self.t_dev, fecha=self.hoy)
        self.assertEqual(ej.revisiones.count(), 2)
        self.client.force_login(self.u_adm)
        r = self.client.post(reverse("frontend:tarea_editar", args=[self.t_dev.pk]), self.datos(seccion=self.bd.pk))
        self.assertEqual(r.status_code, 302)
        self.t_dev.refresh_from_db()
        self.assertEqual((self.t_dev.titulo, self.t_dev.prioridad, self.t_dev.seccion), ("Respaldo nocturno", "baja", self.dev))  # sección intacta
        self.assertEqual([h.hora.strftime("%H:%M") for h in self.t_dev.horarios.all()], ["08:00", "18:00"])
        ej.refresh_from_db()
        self.assertEqual(ej.responsable_principal, self.u_dev.trabajador)
        self.assertEqual([r.hora.strftime("%H:%M") for r in ej.revisiones.all()], ["08:00", "18:00"])

    def test_desactivar_y_boton_visible_solo_para_admin(self):
        asegurar_ejecuciones()  # la tarjeta de hoy ya existe; desactivar no la borra
        self.client.force_login(self.u_adm)
        self.client.post(reverse("frontend:tarea_editar", args=[self.t_dev.pk]), {k: v for k, v in self.datos().items() if k != "activa"})
        self.t_dev.refresh_from_db()
        self.assertFalse(self.t_dev.activa)
        url = reverse("frontend:tarea_editar", args=[self.t_dev.pk])
        self.assertContains(self.client.get(reverse("frontend:tablero")), url)
        self.client.force_login(self.u_dev)
        self.assertNotContains(self.client.get(reverse("frontend:tablero")), url)

    def test_eliminar_con_confirmacion(self):
        asegurar_ejecuciones()
        url = reverse("frontend:tarea_eliminar", args=[self.t_dev.pk])
        self.client.force_login(self.u_dev)
        self.assertEqual(self.client.post(url).status_code, 403)
        self.assertTrue(Tarea.objects.filter(pk=self.t_dev.pk).exists())
        self.client.force_login(self.u_adm)
        self.assertContains(self.client.get(url), "No se puede deshacer")
        self.assertEqual(self.client.post(url).status_code, 302)
        self.assertFalse(Tarea.objects.filter(pk=self.t_dev.pk).exists())
        self.assertFalse(EjecucionTarea.objects.filter(tarea_id=self.t_dev.pk).exists())
        self.assertEqual(self.client.get(reverse("frontend:tablero")).status_code, 200)

    def test_eliminar_desde_el_admin_de_django(self):
        asegurar_ejecuciones()
        su = User.objects.create_superuser("su", "s@s.cl", "x")
        self.client.force_login(su)
        url = reverse("admin:tareas_tarea_delete", args=[self.t_dev.pk])
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.post(url, {"post": "yes"}).status_code, 302)
        self.assertFalse(Tarea.objects.filter(pk=self.t_dev.pk).exists())


class TareaMensualTest(TareasBase):
    def test_solo_se_genera_su_dia_y_ajusta_fin_de_mes(self):
        Tarea.objects.create(titulo="Cierre", seccion=self.dev, dia_mes=31)
        ids = lambda f: set(EjecucionTarea.objects.filter(fecha=f).values_list("tarea__titulo", flat=True))
        asegurar_ejecuciones(date(2027, 2, 27)); self.assertNotIn("Cierre", ids(date(2027, 2, 27)))
        asegurar_ejecuciones(date(2027, 2, 28)); self.assertIn("Cierre", ids(date(2027, 2, 28)))  # febrero: último día
        asegurar_ejecuciones(date(2027, 3, 30)); self.assertNotIn("Cierre", ids(date(2027, 3, 30)))
        asegurar_ejecuciones(date(2027, 3, 31)); self.assertIn("Cierre", ids(date(2027, 3, 31)))
        asegurar_ejecuciones(date(2027, 3, 31)); self.assertIn("Respaldo diario", ids(date(2027, 3, 31)))  # las diarias siguen

    def test_formulario_mensual(self):
        self.client.force_login(self.u_dev_crea)
        datos = {"titulo": "Mensual X", "seccion": self.dev.pk, "prioridad": "media", "mensual": "on"}
        r = self.client.post(reverse("frontend:tarea_nueva"), datos)
        self.assertIn("fecha_mensual", r.context["form"].errors)  # exige elegir el día
        self.client.post(reverse("frontend:tarea_nueva"), {**datos, "fecha_mensual": "2027-05-15"})
        self.assertEqual(Tarea.objects.get(titulo="Mensual X").dia_mes, 15)
