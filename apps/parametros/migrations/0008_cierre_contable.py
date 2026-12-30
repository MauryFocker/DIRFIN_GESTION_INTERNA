from django.db import migrations


def crear(apps, schema_editor):
    Seccion = apps.get_model("parametros", "Seccion")
    Categoria = apps.get_model("parametros", "CategoriaTicket")
    sec, _ = Seccion.objects.get_or_create(nombre="Cierre Contable")
    for nombre in ("Cierre Anual", "Cierre Mensual"):
        Categoria.objects.get_or_create(seccion=sec, nombre=nombre)


class Migration(migrations.Migration):
    dependencies = [("parametros", "0007_estado_reingresado")]
    operations = [migrations.RunPython(crear, migrations.RunPython.noop)]
