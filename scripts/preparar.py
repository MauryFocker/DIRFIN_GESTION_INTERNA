"""Prepara un equipo nuevo: crea .env (si falta) y la base MySQL. Uso: python scripts/preparar.py"""
import getpass, secrets, sys
from pathlib import Path

import MySQLdb

raiz = Path(__file__).resolve().parent.parent
env = raiz / ".env"
if not env.exists():
    print("Configuración de MySQL (Enter = valor por defecto)")
    host = input("  Host [127.0.0.1]: ").strip() or "127.0.0.1"
    user = input("  Usuario [root]: ").strip() or "root"
    pwd = getpass.getpass("  Contraseña: ")
    base = input("  Nombre de la base [ticket_dai]: ").strip() or "ticket_dai"
    plantilla = (raiz / ".env.example").read_text(encoding="utf-8")
    cambios = {"SECRET_KEY": secrets.token_urlsafe(50), "DB_NAME": base, "DB_USER": user, "DB_PASSWORD": pwd, "DB_HOST": host}
    env.write_text("\n".join(
        f"{l.split('=')[0]}={cambios[l.split('=')[0]]}" if "=" in l and l.split("=")[0] in cambios else l
        for l in plantilla.splitlines()) + "\n", encoding="utf-8")
    print("  .env creado.")
cfg = dict(l.split("=", 1) for l in env.read_text(encoding="utf-8").splitlines() if "=" in l and not l.startswith("#"))
try:
    c = MySQLdb.connect(host=cfg["DB_HOST"], port=int(cfg.get("DB_PORT", 3306)), user=cfg["DB_USER"], passwd=cfg["DB_PASSWORD"])
    c.cursor().execute(f"CREATE DATABASE IF NOT EXISTS `{cfg['DB_NAME']}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
    print(f"  Base «{cfg['DB_NAME']}» lista.")
except Exception as e:
    sys.exit(f"No pude conectar a MySQL: {e}\nVerifica que MySQL esté encendido y los datos de .env.")
