"""Comprueba las firmas locales contra las identidades y huellas del sistema."""

from pathlib import Path
import sys

from flask import Flask

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.auth import DIRECTOR_USERNAME
from app.config import Config
from app.db_mysql import get_conn, init_mysql
from app.director_signature import expected_signature
from app.teacher_signature import _registry, path_for


def verify():
    conn = get_conn()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute('''SELECT p.idpersona,p.nombres,p.apellidos,c.usuario,c.rol
                       FROM credenciales c JOIN personas p ON p.idpersona=c.idpersona
                       WHERE c.rol='direccion' AND c.usuario=%s''', (DIRECTOR_USERNAME,))
        direction = cur.fetchone()
        if not direction:
            raise RuntimeError('Falta la identidad de Dirección en MySQL.')
        expected_signature(direction)
        entries = _registry()
        if not entries:
            raise RuntimeError('El registro de firmas docentes está vacío.')
        for key, signature in entries.items():
            cur.execute('''SELECT p.idpersona,p.nombres,p.apellidos,c.usuario
                           FROM credenciales c JOIN personas p ON p.idpersona=c.idpersona
                           WHERE c.rol='docente' AND p.idpersona=%s AND c.usuario=%s''',
                        (key, signature.get('usuario')))
            teacher = cur.fetchone()
            if not teacher or str(teacher['idpersona']) != key or signature.get('nombre') != (
                teacher['nombres'] + ' ' + teacher['apellidos']
            ):
                raise RuntimeError('El registro de una firma docente no coincide con su cuenta.')
            path_for(signature, teacher)
        print(f'Firmas compatibles con MySQL: Dirección y {len(entries)} firma(s) docente(s).')
    finally:
        cur.close()
        conn.close()


if __name__ == '__main__':
    app = Flask(__name__)
    app.config.from_object(Config)
    init_mysql(app)
    verify()
