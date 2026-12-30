from django.db import migrations


def copiar(apps, schema_editor):
    Tarea = apps.get_model("tareas", "Tarea")
    Ejecucion = apps.get_model("tareas", "EjecucionTarea")
    for t in Tarea.objects.exclude(responsable_principal=None):
        Ejecucion.objects.filter(tarea=t).update(responsable_principal=t.responsable_principal_id)


class Migration(migrations.Migration):
    dependencies = [("tareas", "0003_horarios_y_responsables")]
    operations = [migrations.RunPython(copiar, migrations.RunPython.noop)]
