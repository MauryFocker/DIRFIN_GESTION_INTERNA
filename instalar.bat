@echo off
rem Instalación rápida en un equipo nuevo: entorno, dependencias, .env, base, migraciones y certificado.
cd /d "%~dp0"
where python >nul 2>&1 || (echo Instala Python 3.12+ desde python.org ^(marca "Add to PATH"^) y repite. & pause & exit /b 1)
if not exist .venv python -m venv .venv
call .venv\Scripts\activate
python -m pip install -q -r requirements.txt || (echo Fallo al instalar dependencias. & pause & exit /b 1)
python scripts\preparar.py || (pause & exit /b 1)
if not exist certs\dev.crt python scripts\generar_certificado.py
python manage.py migrate || (pause & exit /b 1)
if exist respaldo_dai.zip (python scripts\restaurar.py || (pause & exit /b 1)) else (echo.& echo Crea ahora el usuario administrador:& python manage.py createsuperuser)
echo.
echo Listo. Para iniciar el servidor ejecuta iniciar_servidor.bat y abre https://localhost/
pause
