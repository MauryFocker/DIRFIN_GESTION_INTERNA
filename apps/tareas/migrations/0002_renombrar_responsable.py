from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("tareas", "0001_initial")]
    operations = [migrations.RenameField("tarea", "asignado_a", "responsable_principal")]
