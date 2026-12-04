"""Firmas docentes privadas por identidad y archivos inmutables por huella."""
import hashlib
import json
import re
from pathlib import Path
from werkzeug.exceptions import ServiceUnavailable

ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = ROOT / 'private/firmas_docentes'
REGISTRY = DIRECTORY / 'registro.json'


def _registry():
    if not REGISTRY.exists():
        return {}
    try:
        data = json.loads(REGISTRY.read_text(encoding='utf-8'))
        if data.get('version') != 1 or not isinstance(data.get('docentes'), dict):
            raise ValueError()
        return data['docentes']
    except (OSError, ValueError) as exc:
        raise ServiceUnavailable('El registro privado de firmas docentes no es válido.') from exc


def current(teacher):
    entry = _registry().get(str(teacher.get('idpersona')))
    if entry is None:
        return None
    if entry.get('idpersona') != teacher.get('idpersona'):
        raise ServiceUnavailable('La firma docente no corresponde a la identidad de la ficha.')
    path_for(entry, teacher)
    return dict(entry)


def path_for(stamp, teacher):
    if stamp is None:
        return None
    if not isinstance(stamp, dict) or stamp.get('idpersona') != teacher.get('idpersona'):
        raise ServiceUnavailable('La firma docente no corresponde a la identidad de la ficha.')
    digest = stamp.get('sha256', '')
    if not isinstance(digest, str) or not re.fullmatch(r'[0-9a-f]{64}', digest):
        raise ServiceUnavailable('Referencia de firma docente inválida.')
    # No aceptar rutas provenientes del contenido ni del nombre de usuario.
    path = DIRECTORY / (digest + '.png')
    try:
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError()
    except (OSError, ValueError) as exc:
        raise ServiceUnavailable('Falta o cambió la firma docente registrada. Restaure el respaldo antes de exportar.') from exc
    return path


def for_document(row):
    content = row['contenido']
    teacher = content.get('docente', {})
    # Las fichas editables usan el registro vigente; el envío captura incluso
    # la ausencia (None). Un envío histórico sin sello nunca toma otra firma.
    if row['estado'] in ('Borrador', 'Observada') and not row.get('_documento_enviado'):
        return current(teacher)
    stamp = content.get('firma_docente')
    path_for(stamp, teacher)
    return stamp
