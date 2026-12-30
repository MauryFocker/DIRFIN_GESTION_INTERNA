import django.db.models.deletion
from django.db import migrations, models


def datos(apps, schema_editor):
    Seccion = apps.get_model("parametros", "Seccion")
    Sub = apps.get_model("parametros", "SubCategoria")
    Cat = apps.get_model("parametros", "CategoriaTicket")
    sec = Seccion.objects.get(nombre="Contabilidad")
    for n in ("Error de digitación", "Error de grabado", "Error archivo XML", "Corregir Archivo INF"):
        Sub.objects.get_or_create(seccion=sec, nombre=n)
    # Los cierres piden el módulo asociado al ticket
    Cat.objects.filter(seccion=sec, nombre__in=["Cierre Anual", "Cierre Mensual"]).update(dato_extra="modulo")


class Migration(migrations.Migration):
    dependencies = [("parametros", "0011_unidad_regimiento_26")]
    operations = [
        migrations.CreateModel(
            name="SubCategoria",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("nombre", models.CharField(max_length=100, verbose_name="Sub-categoría")),
                ("activa", models.BooleanField(default=True, verbose_name="Activa")),
                ("seccion", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="subcategorias", to="parametros.seccion", verbose_name="Sección")),
            ],
            options={"verbose_name": "Sub-categoría", "verbose_name_plural": "Sub-categorías", "ordering": ["seccion", "nombre"]},
        ),
        migrations.AddConstraint(model_name="subcategoria", constraint=models.UniqueConstraint(fields=("seccion", "nombre"), name="subcategoria_unica_por_seccion")),
        migrations.RunPython(datos, migrations.RunPython.noop),
    ]
