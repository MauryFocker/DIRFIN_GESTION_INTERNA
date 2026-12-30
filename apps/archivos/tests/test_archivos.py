import io
import re
import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse

from apps.archivos import lector
from apps.archivos.models import ArchivoInf
from apps.frontend.tests.test_frontend import FrontendBase
from apps.parametros.models import Seccion
from apps.trabajadores.models import Trabajador

NS = (b'<?xml version="1.0" encoding="ISO-8859-1"?><Doc xmlns="http://x/d" xmlns:comun="http://x/c"><Item><comun:Rut>1-9</comun:Rut>'
      b'<Tipo_Documento>3400</Tipo_Documento></Item><Item><comun:Rut>2-7</comun:Rut><Tipo_Documento>1500</Tipo_Documento></Item></Doc>')
XML = b'<?xml version="1.0" encoding="ISO-8859-1"?><Inf><!--c--><Linea><Monto>100</Monto></Linea><Linea><Monto>abc</Monto></Linea></Inf>'
MEDIA = tempfile.mkdtemp()


@override_settings(MEDIA_ROOT=MEDIA)
class ArchivosTest(FrontendBase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        t = Trabajador(rut="555555559", grado="CTB", nombre="Ctb", seccion=Seccion.objects.get(nombre="Contabilidad"), rol=Trabajador.CONTABLE)
        t._password = "482915673"
        t.save()
        cls.ctb = t.usuario

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def subir(self, nombre="a.xml", data=XML, tipo="INF_EFECTIVO", unidad="HOSPITAL"):
        self.client.force_login(self.ctb)
        return self.client.post(reverse("frontend:archivos"), {"unidad_informante": unidad, "tipo": tipo, "archivo": SimpleUploadedFile(nombre, data)})

    def test_subir_editar_restaurar(self):
        r = self.subir()
        a = ArchivoInf.objects.get()
        self.assertRedirects(r, f"{reverse('frontend:archivos')}?v={a.actual.pk}")
        v1 = a.actual
        r = self.client.get(reverse("frontend:archivos"), {"v": v1.pk})
        self.assertContains(r, "&lt;Monto&gt;")  # árbol estilo visor XML
        self.assertEqual([l["v"] for l in lector.leer(XML, "xml")["lineas"] if l["t"] == "hoja"], ["100", "abc"])
        self.client.post(reverse("frontend:archivo_corregir", args=[v1.pk]), {"ed_1": "200"})  # edición suelta de la etiqueta n° 2
        v2 = a.actual
        self.assertEqual(v2.numero, 2)
        self.assertIn("«abc» → «200»", v2.nota)
        with v2.contenido.open("rb") as f:
            data = f.read()
        self.assertIn(b"<Monto>200</Monto>", data)
        self.assertIn(b"<!--c-->", data)  # conserva comentarios
        self.assertTrue(data.startswith(b"<?xml version='1.0' encoding='ISO-8859-1'?>"))
        with v1.contenido.open("rb") as f:  # la versión original no cambia
            self.assertEqual(f.read(), XML)
        self.client.post(reverse("frontend:archivo_restaurar", args=[v1.pk]))
        self.assertEqual((a.actual.numero, a.versiones.count()), (3, 3))
        self.assertEqual(self.client.get(reverse("frontend:archivo_descargar", args=[v2.pk])).status_code, 200)
        self.assertContains(self.client.get(reverse("frontend:archivo_detalle", args=[a.pk])), "Restaurada desde v1")

    def test_xml_malo_y_formatos(self):
        self.subir("m.xml", b"<a><b></a>")
        self.assertIn("mal formado", lector.leer(b"<a><b></a>", "xml")["error"])
        self.assertEqual(len(lector.leer(NS, "xml")["lineas"]), 10)
        self.assertIn("DOCTYPE", lector.leer(b'<!DOCTYPE a [<!ENTITY x "y">]><a>&x;</a>', "xml")["error"])
        self.assertEqual(lector.leer("a;b\n1;2\n".encode(), "csv")["filas"], [["a", "b"], ["1", "2"]])
        from openpyxl import Workbook
        wb, buf = Workbook(), io.BytesIO()
        wb.active.append(["x", 5]); wb.save(buf)
        self.assertEqual(lector.leer(buf.getvalue(), "xlsx")["filas"], [["x", "5"]])
        r = self.subir("a.txt", b"x")
        self.assertIn("archivo", r.context["form"].errors)

    def test_acceso_solo_contabilidad(self):
        for u in (self.u_dev, self.u_jefe):
            self.client.force_login(u)
            for n in ("archivos", "archivos_historial"):
                self.assertEqual(self.client.get(reverse(f"frontend:{n}")).status_code, 403)
        self.subir()
        r = self.client.get(reverse("frontend:archivos_historial"), {"unidad": "HOSPITAL", "tipo": "INF_EFECTIVO"})
        self.assertContains(r, "a.xml")
        self.assertEqual(len(r.context["meses"]), 1)
        self.assertEqual(self.client.get(reverse("frontend:archivos_historial"), {"unidad": "FAE"}).context["total"], 0)  # segregado por unidad


COMP = (b'<?xml version="1.0" encoding="UTF-8"?><Inf>'
        + b"".join(b"<Doc><Tipo_Documento>%s</Tipo_Documento><Monto>1</Monto></Doc>" % t for t in (b"3400", b"1500", b"3400", b"3200"))
        + b"</Inf>")


@override_settings(MEDIA_ROOT=MEDIA)
class ReglasTest(ArchivosTest):
    def test_regla_inicial_y_analisis(self):
        from apps.archivos.models import ReglaArchivo
        self.assertEqual(set(ReglaArchivo.objects.get(tipo="INF_COMPROMISOS", etiqueta="Tipo_Documento").valores),
                         {"3400", "3200", "3300", "3100", "1400", "3000", "2900", "1300"})
        self.subir("c.xml", COMP, "INF_COMPROMISOS")
        a = ArchivoInf.objects.get(nombre="c.xml")
        r = self.client.get(reverse("frontend:archivos"), {"v": a.actual.pk})  # abrir NO revisa
        self.assertEqual((r.context["lectura"]["grupos"], r.context["revisado"]), ([], False))
        self.assertContains(r, "Revisar documento")
        r = self.client.get(reverse("frontend:archivos"), {"v": a.actual.pk, "revisar": 1})
        self.assertEqual([(g["valor"], g["n"]) for g in r.context["lectura"]["grupos"]], [("3200", 1), ("3400", 2)])
        self.assertContains(r, "Guardar cambios y crear nueva versión")
        # tipos sin regla no marcan nada
        self.subir("e.xml", COMP, "INF_EFECTIVO")
        r = self.client.get(reverse("frontend:archivos"), {"v": ArchivoInf.objects.get(nombre="e.xml").actual.pk, "revisar": 1})
        self.assertEqual(r.context["lectura"]["grupos"], [])

    def test_correccion_masiva_una_version(self):
        self.subir("c.xml", COMP, "INF_COMPROMISOS")
        a = ArchivoInf.objects.get(nombre="c.xml")
        self.client.post(reverse("frontend:archivo_corregir", args=[a.actual.pk]), {
            "etq_0": "Tipo_Documento", "val_0": "3200", "nuevo_0": "3500",
            "etq_1": "Tipo_Documento", "val_1": "3400", "nuevo_1": "3600"})
        self.assertEqual(a.versiones.count(), 2)  # un solo guardado = una sola versión
        v2 = a.actual
        self.assertIn("3 valores", v2.nota)
        with v2.contenido.open("rb") as f:
            vals = re.findall(rb"<Tipo_Documento>(\d+)<", f.read())
        self.assertEqual(vals, [b"3600", b"1500", b"3600", b"3500"])
        # sin valor correcto no se crea versión
        self.client.post(reverse("frontend:archivo_corregir", args=[v2.pk]), {"etq_0": "Tipo_Documento", "val_0": "3600", "nuevo_0": ""})
        self.assertEqual(a.versiones.count(), 2)

    def test_agregar_y_eliminar_reglas(self):
        from apps.archivos.models import ReglaArchivo
        self.client.force_login(self.ctb)
        self.client.post(reverse("frontend:regla_agregar"), {"tipo": "INF_DEVENGOS", "etiqueta": "Cuenta", "valores": "1, 2\n3"})
        self.client.post(reverse("frontend:regla_agregar"), {"tipo": "INF_DEVENGOS", "etiqueta": "Cuenta", "valores": "3 4"})
        r = ReglaArchivo.objects.get(tipo="INF_DEVENGOS")
        self.assertEqual(r.valores, ["1", "2", "3", "4"])
        r2 = self.client.post(reverse("frontend:regla_agregar"), {"tipo": "INF_DEVENGOS", "etiqueta": "X", "valores": "9", "next": "/archivos/?v=5&revisar=1&q=a"})
        self.client.post(reverse("frontend:regla_eliminar", args=[r.pk]))
        self.assertFalse(ReglaArchivo.objects.filter(tipo="INF_DEVENGOS", etiqueta="Cuenta").exists())

    def test_next_no_arrastra_revisar(self):
        self.subir("c.xml", COMP, "INF_COMPROMISOS")
        a = ArchivoInf.objects.get(nombre="c.xml")
        r = self.client.get(reverse("frontend:archivos"), {"v": a.actual.pk, "revisar": 1, "q": "x"})
        self.assertNotIn("revisar", r.context["next"])
        self.assertIn("q=x", r.context["next"])

    def test_nombre_de_version_y_archivo_se_mantiene(self):
        self.subir("COMPROMISOS.xml", COMP, "INF_COMPROMISOS")
        a = ArchivoInf.objects.get(nombre="COMPROMISOS.xml")
        self.client.post(reverse("frontend:archivo_corregir", args=[a.actual.pk]), {
            "etq_0": "Tipo_Documento", "val_0": "3200", "nuevo_0": "3500", "etiqueta": "Corregida dic-26 EXTRA"})
        v2 = a.actual
        self.assertEqual(v2.etiqueta, "Corregida dic-2")  # tope de 15 caracteres
        self.assertEqual(v2.rotulo, "Corregida dic-2")
        self.assertEqual(a.versiones.get(numero=1).rotulo, "v1")
        self.assertIn('filename="COMPROMISOS.xml"', self.client.get(reverse("frontend:archivo_descargar", args=[v2.pk]))["Content-Disposition"])
        self.assertContains(self.client.get(reverse("frontend:archivo_detalle", args=[a.pk])), "Corregida dic-2")


    def test_arbol_con_namespaces_conserva_prefijos_y_edicion_viva(self):
        from apps.archivos.models import ReglaArchivo
        ReglaArchivo.objects.create(tipo="INF_DEVENGOS", etiqueta="Tipo_Documento", valores_incorrectos="3400")
        self.subir("n.xml", NS, "INF_DEVENGOS")
        a = ArchivoInf.objects.get(nombre="n.xml")
        r = self.client.get(reverse("frontend:archivos"), {"v": a.actual.pk, "revisar": 1})
        self.assertContains(r, "&lt;comun:Rut&gt;")  # se ve con su prefijo, como en el archivo
        self.assertContains(r, 'class="v-edit"')      # el valor con error es un campo editable en el árbol
        self.assertContains(r, "grupo-input")
        self.client.post(reverse("frontend:archivo_corregir", args=[a.actual.pk]), {"ed_1": "3500", "etiqueta": "arreglo"})
        with a.actual.contenido.open("rb") as f:
            data = f.read()
        self.assertIn(b"<comun:Rut>1-9</comun:Rut>", data)
        self.assertNotIn(b"ns0", data + b"")
        self.assertNotIn(b"ns1", data)
        self.assertIn(b"<Tipo_Documento>3500</Tipo_Documento>", data)
        self.assertEqual(a.actual.rotulo, "arreglo")

    def test_individual_gana_sobre_el_grupo(self):
        self.subir("c.xml", COMP, "INF_COMPROMISOS")
        a = ArchivoInf.objects.get(nombre="c.xml")
        # etiqueta de índice 4 = el segundo 3400: queda con su valor propio
        self.client.post(reverse("frontend:archivo_corregir", args=[a.actual.pk]), {"etq_0": "Tipo_Documento", "val_0": "3400", "nuevo_0": "3600", "ed_4": "3700"})
        with a.actual.contenido.open("rb") as f:
            self.assertEqual(re.findall(rb"<Tipo_Documento>(\d+)<", f.read()), [b"3600", b"1500", b"3700", b"3200"])

    def test_renombrar_y_reemplazar_archivo_base(self):
        self.subir("c.xml", COMP, "INF_COMPROMISOS")
        a = ArchivoInf.objects.get(nombre="c.xml")
        self.client.post(reverse("frontend:archivo_renombrar", args=[a.pk]), {"nombre": "COMPROMISOS_nov"})
        a.refresh_from_db()
        self.assertEqual(a.nombre, "COMPROMISOS_nov.xml")  # conserva la extensión
        completo = COMP.replace(b"</Inf>", b"<Doc><Tipo_Documento>3600</Tipo_Documento></Doc></Inf>")
        r = self.client.post(reverse("frontend:archivo_reemplazar", args=[a.pk]), {"archivo": SimpleUploadedFile("otro.xml", completo), "etiqueta": "completo"})
        self.assertEqual((a.versiones.count(), a.actual.rotulo, a.versiones.get(numero=1).rotulo), (2, "completo", "v1"))
        self.assertIn("reemplazado", a.actual.nota)
        with a.actual.contenido.open("rb") as f:
            self.assertEqual(f.read(), completo)
        self.client.post(reverse("frontend:archivo_reemplazar", args=[a.pk]), {"archivo": SimpleUploadedFile("malo.csv", b"a;b")})
        self.assertEqual(a.versiones.count(), 2)  # otro formato: rechazado
