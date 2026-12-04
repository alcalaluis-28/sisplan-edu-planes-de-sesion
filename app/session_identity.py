"""Identidad inmutable y huella del contenido que el docente revisa."""
import hashlib,json
from .session_schema import FIELDS


def creation_code(idplan,year):
    return f'SIS-{int(year):04d}-{int(idplan):06d}'


def content_digest(content):
    # Metadatos de almacenamiento, aprobación y archivos retirados no son redacción.
    data={k:content.get(k,'') for k in FIELDS}
    data.update({k:content.get(k,default) for k,default in (
        ('docente',{}),('imagenes',[]),('curriculo',None),('bloques',{}),
        ('version_formulario',1),('formato_bloques',1))})
    return hashlib.sha256(json.dumps(data,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
