"""Cambio obligatorio de clave para cuentas institucionales; compatible con cuentas existentes."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from flask import Flask
from app.config import Config
from app.db_mysql import get_conn,init_mysql
app=Flask(__name__);app.config.from_object(Config);init_mysql(app)
conn=get_conn();cur=conn.cursor()
try:
    cur.execute("SHOW COLUMNS FROM credenciales LIKE 'requiere_cambio'")
    if cur.fetchone() is None:
        cur.execute('ALTER TABLE credenciales ADD COLUMN requiere_cambio BOOLEAN NOT NULL DEFAULT FALSE')
    conn.commit();print('P4: cambio inicial de contraseña disponible.')
finally:cur.close();conn.close()
