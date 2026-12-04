"""Migración aditiva P1. Se puede repetir sin borrar datos existentes."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db_mysql import get_conn, init_mysql
from app.config import Config
from flask import Flask

app = Flask(__name__)
app.config.from_object(Config)
init_mysql(app)
conn = get_conn()
cur = conn.cursor()
try:
    cur.execute("SHOW COLUMNS FROM credenciales LIKE 'auth_version'")
    if cur.fetchone() is None:
        cur.execute("ALTER TABLE credenciales ADD COLUMN auth_version INT NOT NULL DEFAULT 1")
    cur.execute("""
        CREATE TABLE IF NOT EXISTS intentos_login (
            clave CHAR(64) PRIMARY KEY,
            intentos SMALLINT NOT NULL DEFAULT 0,
            ventana_inicio DATETIME NOT NULL,
            bloqueado_hasta DATETIME NULL
        )
    """)
    conn.commit()
    from app.uploads import mover_imagenes_anteriores
    movidos = mover_imagenes_anteriores()
    print(f"Migración P1 aplicada. Imágenes privadas migradas: {movidos}.")
finally:
    cur.close()
    conn.close()
