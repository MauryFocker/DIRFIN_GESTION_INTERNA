@echo off
rem Levanta Ticketera DAI por HTTPS en el puerto 443
cd /d "%~dp0"
call .venv\Scripts\activate
python manage.py runserver_plus 0.0.0.0:443 --cert-file certs\dev.crt --key-file certs\dev.key
