"""Comentarios anclados al PDF inmutable de cada envío; acceso por propietario y rol."""
import io,json,math,uuid
from flask import Blueprint,jsonify,request,send_file
from pypdf import PdfReader
from werkzeug.exceptions import BadRequest,Conflict,NotFound
from ..auth import requiere_rol
from ..db_mysql import get_conn
from .sesiones import access,actor
from ..session_export import generate
from ..time_display import utc_iso
revision_bp=Blueprint('revision',__name__)

def session(q,id):
 q.execute('SELECT * FROM plansesion WHERE idplan=%s FOR UPDATE',(id,));row=q.fetchone();access(row);return row

def sent(q,id,revision):
 q.execute("SELECT contenido FROM sesion_eventos WHERE idplan=%s AND revision_contenido=%s AND accion='Enviada' ORDER BY idevento DESC LIMIT 1",(id,revision));r=q.fetchone()
 if not r:raise NotFound('No existe un envío con esa revisión.')
 return json.loads(r['contenido'])

def document(q,row,revision):
 q.execute('SELECT pdf,paginas FROM revision_documentos WHERE idplan=%s AND revision=%s',(row['idplan'],revision));doc=q.fetchone()
 if doc:return doc
 content=sent(q,row['idplan'],revision)
 pdf=generate({**row,'contenido':content,'estado':'Pendiente','version_contenido':revision},'pdf')
 pages=len(PdfReader(io.BytesIO(pdf)).pages)
 q.execute('INSERT INTO revision_documentos VALUES (%s,%s,%s,%s,UTC_TIMESTAMP())',(row['idplan'],revision,pdf,pages))
 return {'pdf':pdf,'paginas':pages}

def editable(row,revision):
 if row['estado']!='Pendiente' or row['revision_contenido']!=revision:raise Conflict('Solo se puede comentar la revisión que está pendiente de Dirección.')

def values(data,pages):
 if not isinstance(data,dict):raise BadRequest('El comentario debe ser un objeto JSON.')
 text=data.get('texto');page=data.get('pagina');x=data.get('x');y=data.get('y')
 if not isinstance(text,str) or not text.strip() or len(text)>4000:raise BadRequest('Escriba un comentario de hasta 4000 caracteres.')
 if type(page) is not int or not 1<=page<=pages:raise BadRequest('Página inválida.')
 if any(type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=1 for v in (x,y)):raise BadRequest('Posición inválida.')
 return text.strip(),page,x,y

@revision_bp.get('/<int:id>/revisiones')
@requiere_rol('docente','direccion')
def listing(id):
 c=get_conn();q=c.cursor(dictionary=True)
 try:
  row=session(q,id)
  q.execute("SELECT revision_contenido AS revision,MAX(fecha) AS fecha FROM sesion_eventos WHERE idplan=%s AND accion='Enviada' GROUP BY revision_contenido ORDER BY revision_contenido DESC",(id,));revisions=q.fetchall()
  for r in revisions:r['fecha']=utc_iso(r['fecha'])
  q.execute('''SELECT n.*,CONCAT(p.nombres,' ',p.apellidos) AS autor FROM revision_comentarios n
   JOIN personas p ON p.idpersona=n.idactor WHERE n.idplan=%s AND (n.publicado=TRUE OR %s=TRUE) ORDER BY n.creado,n.id''',(id,actor()['rol']=='direccion'));notes=q.fetchall()
  for n in notes:
   n['creado']=utc_iso(n['creado']);n['editado']=utc_iso(n['editado']);n['puede_editar']=actor()['rol']=='direccion' and n['idactor']==actor()['idpersona']
  c.commit();return jsonify(revisiones=revisions,comentarios=notes,revision_actual=row['revision_contenido'],editable=actor()['rol']=='direccion' and row['estado']=='Pendiente')
 finally:q.close();c.close()

@revision_bp.get('/<int:id>/revisiones/<int:rev>/pdf')
@requiere_rol('docente','direccion')
def pdf(id,rev):
 c=get_conn();q=c.cursor(dictionary=True)
 try:
  row=session(q,id);data=document(q,row,rev);c.commit()
  return send_file(io.BytesIO(data['pdf']),mimetype='application/pdf',download_name=f'revision_{rev}.pdf')
 except Exception:c.rollback();raise
 finally:q.close();c.close()

@revision_bp.post('/<int:id>/revisiones/<int:rev>/comentarios')
@requiere_rol('direccion')
def add(id,rev):
 c=get_conn();q=c.cursor(dictionary=True)
 try:
  row=session(q,id);editable(row,rev);doc=document(q,row,rev);data=request.get_json(silent=True) or {};text,page,x,y=values(data,doc['paginas'])
  try:ident=str(uuid.UUID(data.get('id','')))
  except (ValueError,TypeError,AttributeError):raise BadRequest('Identificador de comentario inválido.')
  q.execute('SELECT * FROM revision_comentarios WHERE id=%s',(ident,));old=q.fetchone()
  if old:
   if (old['idplan'],old['revision'],old['idactor'],old['texto'],old['pagina'],old['x'],old['y'])!=(id,rev,actor()['idpersona'],text,page,x,y):raise Conflict('Identificador ya utilizado.')
  else:q.execute('INSERT INTO revision_comentarios (id,idplan,revision,idactor,pagina,x,y,texto,creado,editado) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,UTC_TIMESTAMP(),UTC_TIMESTAMP())',(ident,id,rev,actor()['idpersona'],page,x,y,text))
  c.commit();return jsonify(id=ident)
 except Exception:c.rollback();raise
 finally:q.close();c.close()

@revision_bp.route('/<int:id>/revisiones/<int:rev>/comentarios/<ident>',methods=['PUT','DELETE'])
@requiere_rol('direccion')
def change(id,rev,ident):
 c=get_conn();q=c.cursor(dictionary=True)
 try:
  row=session(q,id);editable(row,rev);q.execute('SELECT * FROM revision_comentarios WHERE id=%s AND idplan=%s AND revision=%s FOR UPDATE',(ident,id,rev));old=q.fetchone()
  if not old or old['idactor']!=actor()['idpersona']:raise NotFound('Comentario no disponible.')
  data=request.get_json(silent=True) or {}
  if not isinstance(data,dict):raise BadRequest('El comentario debe ser un objeto JSON.')
  if data.get('version')!=old['version']:raise Conflict('El comentario cambió. Vuelva a abrirlo.')
  if request.method=='DELETE':q.execute('DELETE FROM revision_comentarios WHERE id=%s',(ident,))
  else:
   text,page,x,y=values({**old,**data},document(q,row,rev)['paginas'])
   q.execute('UPDATE revision_comentarios SET texto=%s,version=version+1,editado=UTC_TIMESTAMP() WHERE id=%s',(text,ident))
  c.commit();return jsonify(ok=True)
 except Exception:c.rollback();raise
 finally:q.close();c.close()
