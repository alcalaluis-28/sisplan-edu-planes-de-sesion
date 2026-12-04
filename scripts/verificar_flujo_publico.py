"""Prueba de integración para una demostración recién creada y descartable."""

import secrets
import sys
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import create_app
from app.auth import DIRECTOR_USERNAME
from app.db_mongo import get_mongo
from app.session_schema import REQUIRED
from app.session_store import reconcile
from preparar_demostracion import ACCESS_FILE, TEACHER


def verify():
    config = dict(line.split('=', 1) for line in (ROOT / '.env').read_text().splitlines()
                  if '=' in line and not line.lstrip().startswith('#'))
    if not config.get('COMPOSE_PROJECT_NAME', '').startswith('sisplan_publico_'):
        raise RuntimeError('Ejecuta esta prueba en una instalación pública descartable.')
    credentials = dict(line.split('=', 1) for line in ACCESS_FILE.read_text().splitlines())
    app = create_app()
    client = app.test_client()

    def request(method, path, token=None, payload=None):
        headers = {'Idempotency-Key': uuid4().hex}
        if token:
            headers['Authorization'] = f'Bearer {token}'
        response = client.open('/api/' + path, method=method, json=payload, headers=headers)
        if response.status_code != 200:
            raise RuntimeError(f'{method} {path}: HTTP {response.status_code} {response.get_json()}')
        return response

    def login(username):
        def sign_in(password):
            return request('POST', 'auth/login', payload={'usuario': username, 'clave': password}).json['token']

        initial = credentials[username]
        password = secrets.token_urlsafe(15)
        request('POST', 'auth/cambiar-clave', sign_in(initial),
                {'clave_actual': initial, 'clave_nueva': password})
        return sign_in(password)

    assert request('GET', 'health').json == {'status': 'OK', 'mysql': 'OK', 'mongodb': 'OK'}
    teacher = login(TEACHER)
    director = login(DIRECTOR_USERNAME)
    assert request('GET', 'curriculo/?grado=4', teacher).json['items']
    assert request('GET', 'usuarios/', director).json['total'] == 2
    content = dict.fromkeys(REQUIRED, 'Contenido de la prueba de integración.')
    content.update(area='Matemática', grado='4', seccion='A', tema='Prueba pública SISPLAN EDU')
    session = request('POST', 'sesiones/', teacher, {'contenido': content}).json
    path = f"sesiones/{session['idplan']}"

    def submit(current):
        preview = request('GET', path + '/revision-previa', teacher)
        assert preview.data.startswith(b'%PDF-')
        return request('POST', path + '/enviar', teacher, {
            'version': current['version'], 'confirmado': True,
            'confirmacion': preview.headers['X-SISPLAN-Confirmacion'],
        }).json

    pending = submit(session)
    revision = pending['revision_contenido']
    note = str(uuid4())
    request('POST', f'{path}/revisiones/{revision}/comentarios', director, {
        'id': note, 'texto': 'Comprueba el criterio de evaluación.',
        'pagina': 1, 'x': 0.4, 'y': 0.5,
    })
    observed = request('PUT', path + '/observar', director, {
        'version': pending['version'], 'comentario': 'Revisar la evidencia.',
    }).json
    assert observed['estado'] == 'Observada'
    content['evidencia'] = 'Evidencia corregida.'
    corrected = request('PUT', path, teacher, {'version': observed['version'], 'contenido': content}).json
    pending = submit(corrected)
    approved = request('PUT', path + '/aprobar', director, {'version': pending['version']}).json
    assert approved['estado'] == 'Aprobada'
    detail = request('GET', path, director).json
    assert detail['contenido']['firma_docente']
    assert detail['contenido']['aprobacion']
    revisions = request('GET', path + '/revisiones', teacher).json
    assert len(revisions['revisiones']) == 2
    assert any(comment['id'] == note for comment in revisions['comentarios'])
    assert request('GET', path + '/pdf', teacher).data.startswith(b'%PDF-')
    assert request('GET', path + '/docx', teacher).data.startswith(b'PK')
    assert request('GET', 'reportes/exportar/pdf', director).data.startswith(b'%PDF-')
    assert request('GET', 'reportes/exportar/xlsx', director).data.startswith(b'PK')
    with app.app_context():
        reconcile()
        replica = get_mongo().planes_sesion.find_one({'idplan': session['idplan']})
    assert replica['estado'] == 'Aprobada' and replica['version'] == approved['version']
    print('Flujo público verificado: cuentas, catálogo, revisión, firmas, Word, PDF, Excel y réplica.')


if __name__ == '__main__':
    verify()
