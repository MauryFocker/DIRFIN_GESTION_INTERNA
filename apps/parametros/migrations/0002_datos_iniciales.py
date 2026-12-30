from django.db import migrations

SECCIONES = ["Desarrollo", "Base de Datos"]

ESTADOS = [  # tipo, color, orden
    ("creado", "#6c757d", 1),
    ("asignado", "#0d6efd", 2),
    ("aceptado", "#0dcaf0", 3),
    ("en_curso", "#fd7e14", 4),
    ("en_revision", "#ffc107", 5),
    ("terminado", "#198754", 6),
]

CATEGORIAS = {  # sección -> [(nombre, dato_extra)]
    "Base de Datos": [
        ("Creación Usuario SAFI", "ninguno"),
        ("Eliminación Usuario SAFI", "ninguno"),
        ("Modificación Usuario SAFI", "ninguno"),
        ("Soporte informático (impresoras, configuración PC, instalación de programas, configuración de Office)", "ninguno"),
        ("Crear Usuario en ARVIFUNC", "ninguno"),
        ("Modificar Usuario en ARVIFUNC", "ninguno"),
    ],
    "Desarrollo": [
        ("Selector de Módulo", "modulo"),
        ("Modificar en la base de datos", "ninguno"),
        ("Actualización de Programa", "programa"),
        ("Actualización de Reporte", "reporte"),
        ("Creación de Programa", "programa_nuevo"),
    ],
}


def cargar(apps, schema_editor):
    Seccion = apps.get_model("parametros", "Seccion")
    Estado = apps.get_model("parametros", "EstadoTicket")
    Categoria = apps.get_model("parametros", "CategoriaTicket")
    for nombre in SECCIONES:
        Seccion.objects.get_or_create(nombre=nombre)
    for tipo, color, orden in ESTADOS:
        Estado.objects.get_or_create(tipo_estado=tipo, defaults={"color_estado": color, "orden": orden})
    for seccion, items in CATEGORIAS.items():
        sec = Seccion.objects.get(nombre=seccion)
        for nombre, extra in items:
            Categoria.objects.get_or_create(seccion=sec, nombre=nombre, defaults={"dato_extra": extra})


class Migration(migrations.Migration):
    dependencies = [("parametros", "0001_initial")]
    operations = [migrations.RunPython(cargar, migrations.RunPython.noop)]
