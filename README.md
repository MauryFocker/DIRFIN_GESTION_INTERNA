# Ticketera DAI

Sistema de tickets y control de tareas del Departamento de TI.
Django + MySQL (local o NAS) + Bootstrap 5. Servidor HTTPS en el puerto 443.

## Estructura

```
config/          Proyecto Django (settings, urls)
apps/            Todas las aplicaciones
  parametros/    Cat�logos: categor�as, importancia, tipos de soporte, unidades, secciones
  trabajadores/  Trabajadores y roles por departamento
  tickets/       Tickets y trazabilidad (base de los reportes)
    models/ views/ admin/ tests/ urls.py
templates/ static/ scripts/ docs/ certs/ logs/
```

## Puesta en marcha

**Rápido (Windows):** instala Python 3.12+ y MySQL, clona el repo y ejecuta `instalar.bat`; luego `iniciar_servidor.bat`.

Manual:

1. `python -m venv .venv` y `.venv\Scripts\pip install -r requirements.txt`
2. Copia `.env.example` a `.env` y completa `SECRET_KEY` y los datos `DB_*`.
3. Ejecuta `docs/preparar_mysql.sql` en tu MySQL (crea base y usuario).
4. `python scripts/generar_certificado.py` (certificado autofirmado de desarrollo).
5. `python manage.py migrate` y `python manage.py createsuperuser`
6. `iniciar_servidor.bat` ? https://localhost/

## Base de datos en el NAS

Solo cambia `DB_HOST` (IP/nombre del NAS) y credenciales en `.env`; el c�digo no cambia.
El MySQL del NAS debe aceptar conexiones remotas al usuario `ticketera` (host `%` o la IP de tu PC).
