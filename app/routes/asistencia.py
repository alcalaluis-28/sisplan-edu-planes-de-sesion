from flask import Blueprint,jsonify,request
from werkzeug.exceptions import NotFound,BadRequest
from ..auth import requiere_rol
from ..db_mysql import get_conn
from .. import assistance
from .sesiones import actor,load,editable,mutate
asistencia_bp=Blueprint('asistencia',__name__)
@asistencia_bp.get('/estado')
@requiere_rol('docente')
def status():return jsonify(assistance.status(actor()['idpersona']))
@asistencia_bp.get('/sesiones/<int:idplan>')
@requiere_rol('docente')
def history(idplan):
    session=load(idplan);conn=get_conn();cur=conn.cursor(dictionary=True)
    try:
        cur.execute('SELECT * FROM ia_solicitudes WHERE idplan=%s AND idpersona=%s ORDER BY creado DESC,idsolicitud DESC LIMIT 10',(idplan,actor()['idpersona']))
        return jsonify(items=[assistance.public(r,session['contenido']) for r in cur.fetchall()])
    finally:cur.close();conn.close()
@asistencia_bp.post('/sesiones/<int:idplan>')
@requiere_rol('docente')
def generate(idplan):
    payload=request.get_json(silent=True)
    if not isinstance(payload,dict):raise BadRequest('Envíe un objeto JSON.')
    row=load(idplan);editable(row)
    return jsonify(assistance.generate(row,actor()['idpersona'],payload,request.headers.get('Idempotency-Key','')))
@asistencia_bp.get('/solicitudes/<ident>')
@requiere_rol('docente')
def result(ident):
    conn=get_conn();cur=conn.cursor(dictionary=True)
    try:
        cur.execute('SELECT * FROM ia_solicitudes WHERE idsolicitud=%s AND idpersona=%s',(ident,actor()['idpersona']));row=cur.fetchone()
        if not row:raise NotFound()
        return jsonify(assistance.public(row))
    finally:cur.close();conn.close()
@asistencia_bp.post('/sesiones/<int:idplan>/aplicar')
@requiere_rol('docente')
def apply(idplan):return mutate('ia_aplicar',idplan)
