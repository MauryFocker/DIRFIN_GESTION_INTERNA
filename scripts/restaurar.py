"""Carga respaldo_dai.zip (base + archivos) en una base ya migrada. REEMPLAZA los datos actuales."""
import os, subprocess, sys, zipfile
from pathlib import Path

raiz = Path(__file__).resolve().parent.parent
os.chdir(raiz)
os.environ['PYTHONUTF8'] = '1'
zip_ = raiz / "respaldo_dai.zip"
if not zip_.exists():
    sys.exit("No hay respaldo_dai.zip en la raíz del proyecto; se omite la restauración.")
with zipfile.ZipFile(zip_) as z:
    z.extract("datos.json", raiz)
    z.extractall(raiz, [n for n in z.namelist() if n.startswith("media/")])
try:
    subprocess.run([sys.executable, "manage.py", "flush", "--noinput"], check=True)
    subprocess.run([sys.executable, "manage.py", "loaddata", "datos.json"], check=True)
finally:
    (raiz / "datos.json").unlink(missing_ok=True)
print("Respaldo restaurado.")
