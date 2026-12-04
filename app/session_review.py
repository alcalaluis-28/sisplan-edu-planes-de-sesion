"""Confirmación explícita ligada al contenido y al documento previsualizados."""
from flask import current_app
from itsdangerous import URLSafeTimedSerializer,BadSignature,SignatureExpired
from werkzeug.exceptions import BadRequest,Conflict
from .session_identity import content_digest
from .session_schema import missing,validate_duration
from .school import AREAS,validate_curriculum
from .session_export import TEMPLATE_VERSION


def ready(content):
    absent=missing(content)
    if absent:raise BadRequest('Complete antes de revisar y enviar: '+', '.join(absent))
    if content.get('area') not in AREAS:raise BadRequest('Seleccione un área habilitada de Primaria.')
    validate_duration(content);validate_curriculum(content)


def serializer():return URLSafeTimedSerializer(current_app.config['SECRET_KEY'],salt='sisplan-revision-previa-v1')


def check(payload,row,person):
    if payload.get('confirmado') is not True or not isinstance(payload.get('confirmacion'),str):
        raise BadRequest('Revise la vista previa y confirme el envío de esta revisión.')
    try:data=serializer().loads(payload['confirmacion'],max_age=3600)
    except SignatureExpired:raise Conflict('La vista previa expiró. Revise de nuevo antes de enviar.')
    except BadSignature:raise BadRequest('Confirmación de revisión inválida.')
    expected={'idplan':row['idplan'],'idpersona':person['idpersona'],'revision':row['revision_contenido'],
              'contenido_sha256':content_digest(row['contenido']),'plantilla':TEMPLATE_VERSION}
    if not isinstance(data,dict) or any(data.get(k)!=v for k,v in expected.items()):
        raise Conflict('El contenido cambió desde la vista previa. Revise la versión actual antes de enviar.')
    from .teacher_signature import for_document
    if 'firma_docente' not in data or data['firma_docente']!=for_document(row):
        raise Conflict('La firma docente cambió desde la vista previa. Revise de nuevo antes de enviar.')
    return data
