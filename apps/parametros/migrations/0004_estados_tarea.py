from django.db import migrations

ESTADOS = [("pendiente", "#5E6B82", 1), ("en_curso", "#0057B8", 2), ("en_revision", "#6F42C1", 3),
           ("bloqueada", "#E8590C", 4), ("completada", "#198754", 5)]


def cargar(apps, schema_editor):
    Estado = apps.get_model("parametros", "EstadoTarea")
    for tipo, color, orden in ESTADOS:
        Estado.objects.get_or_create(tipo_estado=tipo, defaults={"color_estado": color, "orden": orden})


class Migration(migrations.Migration):
    dependencies = [("parametros", "0003_estadotarea")]
    operations = [migrations.RunPython(cargar, migrations.RunPython.noop)]
