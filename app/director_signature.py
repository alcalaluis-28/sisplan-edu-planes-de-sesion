"""Vínculo privado de firma institucional con la identidad de Dirección."""
import hashlib,json
from pathlib import Path
from werkzeug.exceptions import Conflict

PRIVATE=Path(__file__).resolve().parents[1]/'private'
IMAGE=PRIVATE/'firma_director.png'
CONFIG=PRIVATE/'director_config.json'

def expected_signature(actor):
    if actor.get('rol')!='direccion' or not CONFIG.is_file() or not IMAGE.is_file():
        raise Conflict('La firma institucional no está configurada para esta cuenta de Dirección.')
    try:config=json.loads(CONFIG.read_text(encoding='utf-8'))
    except (OSError,ValueError) as exc:raise Conflict('La configuración privada de la firma no es válida.') from exc
    actual=(actor['nombres']+' '+actor['apellidos']).casefold()
    if (actor['idpersona']!=config.get('idpersona') or actor['usuario']!=config.get('usuario')
            or actual!=str(config.get('nombre','')).casefold()):
        raise Conflict('La firma institucional está vinculada a otra identidad de Dirección.')
    digest=hashlib.sha256(IMAGE.read_bytes()).hexdigest()
    if digest!=config.get('firma_sha256'):
        raise Conflict('La firma institucional cambió. Vuelva a configurar su vínculo antes de aprobar.')
    return 'real'
