from django.db import migrations


def renombrar(apps, schema_editor):
    apps.get_model("parametros", "Seccion").objects.filter(nombre="Cierre Contable").update(nombre="Contabilidad")


class Migration(migrations.Migration):
    dependencies = [("parametros", "0008_cierre_contable")]
    operations = [migrations.RunPython(renombrar, migrations.RunPython.noop)]
