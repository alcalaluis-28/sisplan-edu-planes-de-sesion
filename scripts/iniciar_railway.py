"""Inicializa el esquema en la base asignada por Railway y ejecuta el servidor."""
import os
import subprocess
import sys
from pathlib import Path

from flask import Flask

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.config import Config
from app.db_mysql import get_conn, init_mysql


def main():
    app = Flask(__name__)
    app.config.from_object(Config)
    init_mysql(app)
    schema = (ROOT / 'db/init_mysql.sql').read_text(encoding='utf-8')
    # La plantilla de Railway ya crea la base. Ejecutar el DDL en esa misma base.
    schema = schema[schema.index('CREATE TABLE personas'):]
    schema = schema.replace('CREATE TABLE ', 'CREATE TABLE IF NOT EXISTS ')
    with get_conn() as connection, connection.cursor() as cursor:
        for _ in cursor.execute(schema, multi=True):
            pass
        connection.commit()

    for migration in sorted((ROOT / 'db').glob('migrate_p[1-8].py')):
        subprocess.run([sys.executable, str(migration)], cwd=ROOT, check=True)

    port = int(os.environ.get('PORT', '5000'))
    os.chdir(ROOT)
    os.execv(sys.executable, [
        sys.executable, '-m', 'gunicorn', '--bind', f'0.0.0.0:{port}',
        '--workers', '1', '--threads', '4', '--timeout', '150', 'run:app',
    ])


if __name__ == '__main__':
    main()
