from django.core.management.base import BaseCommand

from apps.tareas.services import asegurar_ejecuciones


class Command(BaseCommand):
    help = "Genera las tarjetas de hoy para todas las tareas diarias activas (programar cada madrugada)."

    def handle(self, *args, **options):
        self.stdout.write(f"Tarjetas creadas: {asegurar_ejecuciones()}")
