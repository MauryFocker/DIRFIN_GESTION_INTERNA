from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("archivos", "0001_inicial")]
    operations = [
        # Los archivos ya cargados pertenecen al Hospital FACH
        migrations.AddField(
            model_name="archivoinf", name="unidad_informante", preserve_default=False,
            field=models.CharField(
                choices=[("FAE", "ARCHIVOS INF FUERZA AÉREA"), ("HOSPITAL", "ARCHIVOS INF HOSPITAL FACH"), ("SAF", "ARCHIVOS INF SERVICIO AEROFOTOGRAMÉTRICO")],
                db_index=True, default="HOSPITAL", max_length=10, verbose_name="Unidad que informa"),
        ),
    ]
