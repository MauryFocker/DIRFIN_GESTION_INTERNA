"""Crea respaldo_dai.zip con toda la base de datos (JSON) y los archivos subidos (media/).
Uso: python scripts/respaldar.py   (se restaura solo con instalar.bat o scripts/restaurar.py)"""
import os, subprocess, sys, zipfile
from pathlib import Path

raiz = Path(__file__).resolve().parent.parent
os.chdir(raiz)
os.environ['PYTHONUTF8'] = '1'
datos = raiz / "datos.tmp.json"
subprocess.run([sys.executable, "manage.py", "dumpdata", "--natural-foreign", "--natural-primary", "--indent", "1",
                "-e", "contenttypes", "-e", "auth.permission", "-e", "sessions", "-e", "admin.logentry", "-o", str(datos)], check=True)
with zipfile.ZipFile(raiz / "respaldo_dai.zip", "w", zipfile.ZIP_DEFLATED) as z:
    z.write(datos, "datos.json")
    for f in (raiz / "media").rglob("*"):
        if f.is_file():
            z.write(f, f.relative_to(raiz).as_posix())
datos.unlink()
print("Listo: respaldo_dai.zip (copia ese archivo a la raíz del proyecto en el otro PC; NO lo subas a GitHub).")
