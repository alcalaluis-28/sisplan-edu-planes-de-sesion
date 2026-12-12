"""Publicación privada anterior al COMMIT; el JSON confirmado apunta a ambos archivos."""
import datetime as dt
import hashlib,uuid
from pathlib import Path
from werkzeug.exceptions import Conflict,ServiceUnavailable
from .session_export import word,convert_pdf,TEMPLATE_VERSION
from .director_signature import expected_signature,IMAGE
from .private_storage import private_directory, private_output
from .time_display import utc_iso
from .session_identity import content_digest

from .private_storage import STATE_ROOT

DIRECTORY=STATE_ROOT/'uploads/aprobados'

def approve(row,actor):
    kind=expected_signature(actor)
    stamp={'tipo':kind,'actor':actor['nombres']+' '+actor['apellidos'],'idactor':actor['idpersona'],
           'fecha':utc_iso(dt.datetime.now(dt.timezone.utc)),
           'plantilla':TEMPLATE_VERSION,'revision':row['revision_contenido'],
           'modo_prueba':False,'codigo_sesion':row['codigo_sesion'],
           'contenido_sha256':content_digest(row['contenido'])}
    if kind=='real':stamp['firma_sha256']=hashlib.sha256(IMAGE.read_bytes()).hexdigest()
    row['contenido']['aprobacion']=stamp
    doc=word(row);pdf=convert_pdf(doc)
    private_directory(DIRECTORY)
    name=uuid.uuid4().hex
    written=[]
    try:
        for extension,data in [('docx',doc),('pdf',pdf)]:
            path=DIRECTORY/(name+'.'+extension)
            with private_output(path) as stream:stream.write(data)
            written.append(path)
            stamp[extension+'_sha256']=hashlib.sha256(data).hexdigest()
    except Exception:
        for path in written:path.unlink(missing_ok=True)
        raise
    stamp['archivo']=name

def archived(row,format):
    stamp=row['contenido'].get('aprobacion')
    if row['estado']!='Aprobada' or not stamp:return None
    name=stamp.get('archivo','')
    if len(name)!=32 or any(c not in '0123456789abcdef' for c in name):raise ServiceUnavailable('Referencia de aprobación inválida.')
    path=DIRECTORY/(name+'.'+format)
    if not path.is_file():raise ServiceUnavailable('Falta el documento aprobado. Restaure el respaldo; no se regenerará una firma histórica.')
    data=path.read_bytes()
    if hashlib.sha256(data).hexdigest()!=stamp.get(format+'_sha256'):raise ServiceUnavailable('El documento aprobado no coincide con su huella de integridad.')
    return data
