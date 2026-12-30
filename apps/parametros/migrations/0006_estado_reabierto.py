from django.db import migrations


def cargar(apps, schema_editor):
    apps.get_model("parametros", "EstadoTicket").objects.get_or_create(
        tipo_estado="reabierto", defaults={"color_estado": "#dc3545", "orden": 7})


class Migration(migrations.Migration):
    dependencies = [("parametros", "0005_alter_estadoticket_tipo_estado")]
    operations = [migrations.RunPython(cargar, migrations.RunPython.noop)]
