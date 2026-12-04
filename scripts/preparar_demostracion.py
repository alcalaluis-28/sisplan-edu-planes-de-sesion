"""Provisiona dos identidades ficticias en una base de datos nueva."""

import hashlib
import io
import json
from pathlib import Path
import secrets
import sys

from flask import Flask
from PIL import Image, ImageDraw, ImageFont
from werkzeug.security import generate_password_hash

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.auth import DIRECTOR_USERNAME
from app.config import Config
from app.db_mysql import get_conn, init_mysql
from app.director_signature import CONFIG, IMAGE
from app.private_storage import private_directory, private_output
from app.school import PADRON
from app.teacher_signature import DIRECTORY, REGISTRY

TEACHER = 'docente.demostracion'
FIXTURE_KEY = 'sisplan-demostracion-docente'
IDENTITIES = ((TEACHER, 'docente', 'Docente', 'Demostración'),
              (DIRECTOR_USERNAME, 'direccion', 'Dirección', 'Demostración'))
ACCESS_FILE = ROOT / 'private/accesos_demostracion.txt'


def stamp(label):
    image = Image.new('RGB', (720, 240), 'white')
    draw = ImageDraw.Draw(image)
    font_path = ROOT / 'app/fonts/DejaVuSans-Bold.ttf'
    draw.rectangle((6, 6, 713, 233), outline='#164673', width=8)
    draw.text((360, 88), 'DEMOSTRACIÓN', font=ImageFont.truetype(str(font_path), 57),
              anchor='mm', fill='#164673')
    draw.text((360, 168), label, font=ImageFont.truetype(str(font_path), 30),
              anchor='mm', fill='#164673')
    buffer = io.BytesIO()
    image.save(buffer, format='PNG')
    return buffer.getvalue()


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode('utf-8')


def account(cur, username, role, given, family):
    password = secrets.token_urlsafe(18)
    cur.execute('INSERT INTO personas(nombres,apellidos) VALUES (%s,%s)', (given, family))
    identity = cur.lastrowid
    table = 'docentes' if role == 'docente' else 'administrativos'
    cur.execute(f'INSERT INTO {table}(idpersona) VALUES (%s)', (identity,))
    cur.execute('''INSERT INTO credenciales(idpersona,usuario,clave_hash,rol,estado,requiere_cambio)
                   VALUES (%s,%s,%s,%s,'activo',TRUE)''',
                (identity, username, generate_password_hash(password), role))
    return identity, password


def prepare(conn):
    cur = conn.cursor(dictionary=True)
    written = []
    try:
        cur.execute("SELECT GET_LOCK('sisplan_demostracion_local', 20) AS acquired")
        if cur.fetchone()['acquired'] != 1:
            raise RuntimeError('Otra inicialización está en curso. Vuelve a intentar.')
        cur.execute("SELECT idpersona FROM padron_importado WHERE clave=%s AND fuente='Demostración SISPLAN EDU'",
                    (FIXTURE_KEY,))
        if cur.fetchone():
            if not all(path.is_file() for path in (PADRON, CONFIG, IMAGE, REGISTRY)):
                raise RuntimeError('Faltan recursos de la demostración existente. Restáuralos antes de continuar.')
            print('La demostración ya existe. Se conservaron las cuentas y contraseñas.')
            return
        cur.execute('SELECT EXISTS (SELECT 1 FROM personas) AS occupied')
        if cur.fetchone()['occupied'] or any(p.exists() for p in (PADRON, CONFIG, IMAGE, DIRECTORY, ACCESS_FILE)):
            raise RuntimeError('La demostración requiere bases y rutas nuevas. Usa --sin-demostracion para datos autorizados.')

        teacher, teacher_password = account(cur, *IDENTITIES[0])
        director, director_password = account(cur, *IDENTITIES[1])
        cur.execute("INSERT INTO padron_importado(clave,idpersona,fuente) VALUES (%s,%s,'Demostración SISPLAN EDU')",
                    (FIXTURE_KEY, teacher))
        demo_teacher = stamp('Docente ficticio')
        demo_director = stamp('Dirección ficticia')
        teacher_hash = hashlib.sha256(demo_teacher).hexdigest()
        director_hash = hashlib.sha256(demo_director).hexdigest()
        access = f'{TEACHER}={teacher_password}\n{DIRECTOR_USERNAME}={director_password}\n'.encode('utf-8')
        files = {
            PADRON: encoded({'fuente': 'Demostración SISPLAN EDU', 'docentes': [
                {'clave': FIXTURE_KEY, 'usuario': TEACHER, 'nombres': 'Docente', 'apellidos': 'Demostración'},
            ]}),
            DIRECTORY / (teacher_hash + '.png'): demo_teacher,
            REGISTRY: encoded({'version': 1, 'docentes': {
                str(teacher): {'idpersona': teacher, 'usuario': TEACHER, 'nombre': 'Docente Demostración',
                               'sha256': teacher_hash},
            }}),
            IMAGE: demo_director,
            CONFIG: encoded({'idpersona': director, 'usuario': DIRECTOR_USERNAME,
                             'nombre': 'Dirección Demostración', 'firma_sha256': director_hash}),
            ACCESS_FILE: access,
        }
        for path, data in files.items():
            if path.parent == PADRON.parent:
                path.parent.mkdir(exist_ok=True)
            else:
                private_directory(path.parent)
            with private_output(path) as stream:
                stream.write(data)
            written.append(path)
    except Exception:
        conn.rollback()
        for path in reversed(written):
            path.unlink(missing_ok=True)
        if written and DIRECTORY.is_dir() and not next(DIRECTORY.iterdir(), None):
            DIRECTORY.rmdir()
        raise
    finally:
        cur.close()
    conn.commit()
    print('Cuentas y firmas de demostración creadas. Las contraseñas están en private/accesos_demostracion.txt.')


if __name__ == '__main__':
    app = Flask(__name__)
    app.config.from_object(Config)
    init_mysql(app)
    connection = get_conn()
    try:
        prepare(connection)
    finally:
        connection.close()
