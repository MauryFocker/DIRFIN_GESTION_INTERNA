from django.apps import AppConfig


class TrabajadoresConfig(AppConfig):
    name = 'apps.trabajadores'

    def ready(self):
        from . import signals  # noqa: F401
