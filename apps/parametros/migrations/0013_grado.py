from django.db import migrations, models

GRADOS = """GBA (AD);General de Brigada Aérea
CDO (AD);Comodoro
CDA (AD);Coronel de Aviación
CDG (AD);Comandante de Grupo
CDG (C);Comandante de Grupo (C)
CDE (AD);Comandante de Escuadrilla
CDB (AD);Capitán de Bandada
TTE (AD);Teniente
STE (AD);Sub Teniente
ALF (AD);Alférez
SOM;Sub Oficial Mayor
SOF;Sub Oficial
SG1;Sargento Primero
SG2;Sargento Segundo
CBO 1;Cabo Primero
CBO 2;Cabo Segundo
CBO;Cabo
ECP;Empleado Civil
PAC;Personal a Contrata"""


def cargar(apps, schema_editor):
    Grado = apps.get_model("parametros", "Grado")
    for linea in GRADOS.splitlines():
        abr, nombre = linea.split(";")
        Grado.objects.update_or_create(abreviacion=abr, defaults={"nombre": nombre, "activo": True})


class Migration(migrations.Migration):
    dependencies = [("parametros", "0012_subcategorias_contabilidad")]
    operations = [
        migrations.CreateModel(
            name="Grado",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("abreviacion", models.CharField(max_length=10, unique=True, verbose_name="Abreviación")),
                ("nombre", models.CharField(max_length=60, verbose_name="Nombre")),
                ("activo", models.BooleanField(default=True, verbose_name="Activo")),
            ],
            options={"verbose_name": "Grado", "verbose_name_plural": "Grados", "ordering": ["pk"]},
        ),
        migrations.RunPython(cargar, migrations.RunPython.noop),
    ]
