"""Editor, revisiones e imágenes con autorización, versiones e idempotencia."""
import hashlib
import io
import json
import re
from pathlib import Path
from bson import ObjectId
from flask import Blueprint, request, jsonify, send_file, current_app
from werkzeug.exceptions import BadRequest, NotFound, Conflict, Forbidden
from ..auth import requiere_rol
from ..db_mysql import get_conn
from ..session_schema import normalize, missing, MOMENTS, validate_duration
from ..session_store import decode
from ..rich_content import normalize_blocks, blocks_for
from ..school import AREAS, assignments, relations, validate_curriculum
from ..uploads import validar_imagen, guardar_imagen, ruta_imagen, eliminar_imagen
from ..time_display import utc_iso,school_year
from ..session_identity import content_digest,creation_code

sesiones_bp = Blueprint('sesiones', __name__)

def actor():
    return request.usuario_actual

def json_text(value):
    return json.dumps(value, ensure_ascii=False, default=str)

def access(row):
    if not row or (actor()['rol'] == 'docente' and row['idautor'] != actor()['idpersona']) or (actor()['rol'] == 'direccion' and row['estado'] == 'Borrador'):
        raise NotFound('La sesión no existe.')

def events(cur, idplan):
    cur.execute('SELECT idevento,version,revision_contenido,accion,actor,fecha,comentario FROM sesion_eventos WHERE idplan=%s ORDER BY idevento', (idplan,))
    rows = cur.fetchall()
    for item in rows:
        item['fecha'] = utc_iso(item['fecha'])
    return rows

def visible(cur, row):
    access(row)
    row = decode(row)
    row['historial'] = events(cur, row['idplan'])
    row['version_contenido'] = row['revision_contenido']
    # Dirección solo revisa lo enviado, nunca cambios que aún prepara el docente.
    if actor()['rol'] == 'direccion' and row['estado'] == 'Observada':
        cur.execute("SELECT contenido,revision_contenido FROM sesion_eventos WHERE idplan=%s AND accion='Enviada' ORDER BY idevento DESC LIMIT 1", (row['idplan'],))
        sent = cur.fetchone()
        if sent:
            row['contenido'] = json.loads(sent['contenido'])
            row['version_contenido'] = sent['revision_contenido']
            row['_documento_enviado'] = True
    cur.execute('''SELECT c.revision_contenido,c.fecha,e.actor FROM sesion_confirmaciones c
                   JOIN sesion_eventos e ON e.idevento=c.idevento WHERE e.idplan=%s ORDER BY c.idconfirmacion DESC LIMIT 1''',(row['idplan'],))
    row['confirmacion_docente']=cur.fetchone()
    if row['confirmacion_docente']:row['confirmacion_docente']['fecha']=utc_iso(row['confirmacion_docente']['fecha'])
    row['faltantes'] = missing(row['contenido'])
    if actor()['rol']=='direccion':row['contenido'].pop('adjuntos_registrados',None)
    for field in ('fechacreacion', 'fechaenvio', 'fechavalidacion'):
        if row.get(field) is not None:
            row[field] = utc_iso(row[field])
    return row

def load(idplan):
    conn = get_conn(); cur = conn.cursor(dictionary=True)
    try:
        cur.execute('SELECT * FROM plansesion WHERE idplan=%s', (idplan,))
        return visible(cur, cur.fetchone())
    finally:
        cur.close(); conn.close()

def editable(row):
    if actor()['rol'] != 'docente' or row['idautor'] != actor()['idpersona']:
        raise Forbidden('Solo el autor puede editar.')
    if row['estado'] not in ('Borrador', 'Observada'):
        raise Conflict('Solo se pueden editar borradores o sesiones observadas.')

def event(cur, row, action, comment='', snapshot=False):
    cur.execute('INSERT INTO sesion_eventos (idplan,version,revision_contenido,accion,idactor,actor,fecha,comentario,contenido) VALUES (%s,%s,%s,%s,%s,%s,UTC_TIMESTAMP(),%s,%s)',
                (row['idplan'], row['version'], row['revision_contenido'], action, actor()['idpersona'], actor()['nombres']+' '+actor()['apellidos'], comment,
                 json_text(row['contenido']) if snapshot else None))
    ident=cur.lastrowid
    from ..notifications import publish
    publish(cur,ident,row,action)
    return ident

def mutate(action, idplan=None):
    payload = request.form.to_dict() if request.files else request.get_json(silent=True)
    if not isinstance(payload, dict):
        raise BadRequest('Envíe un objeto JSON.')
    key = request.headers.get('Idempotency-Key', '')
    if not re.fullmatch(r'[A-Za-z0-9_-]{8,80}', key):
        raise BadRequest('Falta una clave de operación válida (Idempotency-Key).')
    file = request.files.get('imagen')
    digest = ''
    if file:
        error = validar_imagen(file)
        if error:
            raise BadRequest(error)
        digest = hashlib.sha256(file.read()).hexdigest(); file.seek(0)
    fingerprint = hashlib.sha256(json_text([action, idplan, payload, digest]).encode()).hexdigest()
    conn = get_conn(); cur = conn.cursor(dictionary=True)
    new_image = None
    approval_paths = []
    commit_attempted = False
    confirmed=None
    try:
        cur.execute('INSERT IGNORE INTO sesion_operaciones (idactor,clave,huella) VALUES (%s,%s,%s)', (actor()['idpersona'],key,fingerprint))
        cur.execute('SELECT * FROM sesion_operaciones WHERE idactor=%s AND clave=%s FOR UPDATE',(actor()['idpersona'],key))
        op = cur.fetchone()
        if op['huella'] != fingerprint:
            raise Conflict('La clave de operación ya fue utilizada con otros datos.')
        if op['respuesta']:
            conn.commit()
            return jsonify(json.loads(op['respuesta']))
        row = None
        if idplan is not None:
            cur.execute('SELECT * FROM plansesion WHERE idplan=%s FOR UPDATE', (idplan,))
            row = cur.fetchone(); access(row); decode(row)
            try:
                version = int(payload.get('version', -1))
            except (ValueError, TypeError):
                raise BadRequest('Versión inválida.')
            if version != row['version']:
                raise Conflict('La sesión cambió. Recargue antes de continuar; sus cambios aún no se han guardado.')
        if action in ('crear', 'clonar'):
            if action == 'clonar':
                if row['idautor'] != actor()['idpersona']:
                    raise Forbidden()
                content = dict(row['contenido']); content['fechasesion'] = ''; content['clonado_de'] = idplan
            else:
                content = normalize(payload.get('contenido', {})); content['imagenes'] = []; content['curriculo'] = None
                if 'bloques' in content:content['bloques']=normalize_blocks(content['bloques'],[])
            content['anio']=school_year()
            groups=[g for g in assignments(cur,actor()['idpersona']) if g['anio']==content['anio']]
            if groups and not any(g['grado']==content.get('grado') and g['seccion']==content.get('seccion') for g in groups):
                content.update({k:groups[0][k] for k in ('grado','seccion')})
                content['curriculo']=None
            content.pop('aprobacion', None)
            content.pop('firma_docente', None)
            content['docente'] = {k: actor()[k] for k in ('idpersona','nombres','apellidos')}
            cur.execute("INSERT INTO plansesion (idautor,estado,version,sesionjson,mongo_id,fechacreacion,fechasesion) VALUES (%s,'Borrador',1,%s,%s,UTC_TIMESTAMP(),%s)",
                        (actor()['idpersona'],json_text(content),str(ObjectId()),content['fechasesion'] or None))
            row = {'idplan':cur.lastrowid,'version':1,'estado':'Borrador','contenido':content,'revision_contenido':1}
            cur.execute('SELECT YEAR(fechacreacion) AS anio FROM plansesion WHERE idplan=%s',(row['idplan'],))
            row['codigo_sesion']=creation_code(row['idplan'],cur.fetchone()['anio'])
            cur.execute('UPDATE plansesion SET codigo_sesion=%s WHERE idplan=%s',(row['codigo_sesion'],row['idplan']))
            event(cur,row,'Creada')
        else:
            if action in ('guardar','imagen','enviar','reutilizar','ia_aplicar'):
                editable(row)
            content = row['contenido']
            before_digest=content_digest(content)
            if action == 'guardar':
                new = normalize(payload.get('contenido'))
                new['anio']=content.get('anio') or school_year()
                new['docente'] = content['docente']; new['clonado_de'] = content.get('clonado_de')
                new['curriculo'] = None if payload.get('desvincular_curriculo') is True else content.get('curriculo')
                catalog_id = payload.get('catalogo_id')
                if catalog_id:
                    from ..curriculum import find
                    catalog,item=find(catalog_id)
                    new['curriculo'] = {'id':item['id'],'version':catalog['version'],'procedencia':item['procedencia'],'original':item,'estado':catalog['estado']}
                if 'selecciones_curriculares' in payload:
                    from ..curriculum import snapshot
                    new['curriculo']=snapshot(payload['selecciones_curriculares'],new)
                images = payload.get('imagenes', content.get('imagenes', []))
                allowed = {i['id']:i for i in content.get('adjuntos_registrados', [])+content.get('imagenes', [])}
                new['adjuntos_registrados']=list(allowed.values())
                if not isinstance(images,list) or len(images)>12:
                    raise BadRequest('Máximo 12 imágenes por sesión.')
                seen=set(); new['imagenes']=[]
                for im in images:
                    if not isinstance(im,dict) or im.get('id') not in allowed or im['id'] in seen or im.get('momento') not in MOMENTS:
                        raise BadRequest('Imagen u orden inválido.')
                    caption=im.get('descripcion','')
                    if not isinstance(caption,str) or len(caption)>300 or re.search(r'[\x00-\x1f]', caption):
                        raise BadRequest('Descripción de imagen inválida.')
                    seen.add(im['id']);new['imagenes'].append({'id':im['id'],'momento':im['momento'],'descripcion':caption.strip()})
                if 'bloques' in new:
                    new['bloques']=normalize_blocks(new['bloques'],new['imagenes'])
                validate_curriculum(new)
                row['contenido']=new
                prefs={k:new[k] for k in ('anio','grado','seccion','aula','duracion')}
                cur.execute('INSERT INTO preferencias_docente (idpersona,datos) VALUES (%s,%s) ON DUPLICATE KEY UPDATE datos=VALUES(datos)',(actor()['idpersona'],json_text(prefs)))
            elif action == 'ia_aplicar':
                from ..assistance import apply as apply_proposal
                accepted_fields=apply_proposal(cur,row,payload,actor()['idpersona'])
            elif action == 'reutilizar':
                section=payload.get('seccion')
                keys={'proposito':('estandar','competencias','capacidades','desempenos','criterios','proposito','evidencia','instrumento'),
                      'preparacion':('enfoque','acciones','competencia_transversal','desempenos_transversales','preparacion','materiales'),
                      **{m:(m,'tiempo_'+m,'recursos_'+m) for m in MOMENTS}}
                if section not in keys:raise BadRequest('Sección no válida.')
                cur.execute('SELECT idautor,sesionjson FROM plansesion WHERE idplan=%s',(payload.get('origen'),))
                source=cur.fetchone()
                if not source or source['idautor']!=actor()['idpersona']:raise NotFound('Sesión de origen no disponible.')
                source=json.loads(source['sesionjson'])
                if section=='proposito' and (source.get('area')!=content.get('area') or source.get('grado')!=content.get('grado')):
                    raise BadRequest('Para reutilizar el propósito, elija una sesión de la misma área y grado.')
                for field in keys[section]:
                    content[field]=source.get(field,'')
                    content.setdefault('bloques',{}).pop(field,None)
                    if field in source.get('bloques',{}):content['bloques'][field]=source['bloques'][field]
                if section=='proposito':content['curriculo']=source.get('curriculo')
                if section in MOMENTS:
                    content['imagenes']=[i for i in content.get('imagenes',[]) if i['momento']!=section]+[i for i in source.get('imagenes',[]) if i['momento']==section]
                    if len(content['imagenes'])>12:raise BadRequest('La combinación supera 12 imágenes.')
            elif action == 'imagen':
                if not file or payload.get('momento') not in MOMENTS:
                    raise BadRequest('Seleccione imagen y momento.')
                images=content.setdefault('imagenes',[])
                replace=payload.get('reemplazar_id')
                position=next((n for n,i in enumerate(images) if i['id']==replace),None) if replace else None
                if replace and position is None:
                    raise BadRequest('La imagen que desea reemplazar no pertenece a la sesión.')
                if len(images)>=12 and position is None:
                    raise BadRequest('Máximo 12 imágenes por sesión.')
                moment = payload['momento']
                blocks = blocks_for(content, moment)
                try:
                    insert_at = int(payload.get('posicion_bloque', len(blocks)))
                except (TypeError, ValueError):
                    raise BadRequest('Posición de imagen inválida.')
                if not 0 <= insert_at <= len(blocks):
                    raise BadRequest('Posición de imagen inválida.')
                name=guardar_imagen(file,row['mongo_id'])
                new_image = name
                image={'id':name,'momento':payload['momento'],'descripcion':''}
                content.setdefault('adjuntos_registrados',list(images)).append(dict(image))
                if position is None:
                    images.append(image)
                    blocks.insert(insert_at, {'type':'image', 'id':name})
                    content.setdefault('bloques', {})[moment] = blocks
                else:
                    image['descripcion']=images[position].get('descripcion','')
                    images[position]=image
                    for blocks in content.get('bloques',{}).values():
                        for block in blocks:
                            if block.get('type')=='image' and block['id']==replace:block['id']=name
            elif action == 'enviar':
                from ..session_review import ready,check
                ready(content);confirmed=check(payload,row,actor())
                content['firma_docente']=confirmed['firma_docente']
                row['estado']='Pendiente'
                cur.execute('UPDATE plansesion SET fechaenvio=UTC_TIMESTAMP() WHERE idplan=%s',(idplan,))
            elif action in ('aprobar','observar'):
                if row['estado'] != 'Pendiente':
                    raise Conflict('Solo se puede revisar una sesión pendiente de aprobación.')
                comment=payload.get('comentario','')
                if not isinstance(comment,str) or len(comment)>4000 or (action=='observar' and not comment.strip()):
                    raise BadRequest('Escriba una observación de hasta 4000 caracteres.')
                cur.execute('UPDATE revision_comentarios SET publicado=TRUE WHERE idplan=%s AND revision=%s',(idplan,row['revision_contenido']))
                row['estado']='Aprobada' if action=='aprobar' else 'Observada'
                if action=='aprobar':
                    from ..approved_documents import approve
                    approve(row,actor())
                    from ..approved_documents import DIRECTORY
                    approval_paths = [DIRECTORY/(row['contenido']['aprobacion']['archivo']+'.'+ext) for ext in ('docx','pdf')]
                    cur.execute('UPDATE plansesion SET fechavalidacion=UTC_TIMESTAMP() WHERE idplan=%s',(idplan,))
            if 'bloques' in row['contenido']:normalize_blocks(row['contenido']['bloques'],row['contenido'].get('imagenes',[]))
            changed=action not in ('guardar','imagen','reutilizar','ia_aplicar') or before_digest!=content_digest(row['contenido'])
            if changed and action in ('guardar','imagen','reutilizar','ia_aplicar'):row['revision_contenido']+=1
            if changed:row['version']+=1
            cur.execute('UPDATE plansesion SET sesionjson=%s,estado=%s,version=%s,revision_contenido=%s,fechasesion=%s,sincronizado=0 WHERE idplan=%s',
                        (json_text(row['contenido']),row['estado'],row['version'],row['revision_contenido'],row['contenido']['fechasesion'] or None,idplan))
            names={'ia_aplicar':'Propuesta IA aplicada','reutilizar':'Sección reutilizada','guardar':'Guardada','imagen':'Imagen añadida','enviar':'Enviada','aprobar':'Aprobada','observar':'Observada'}
            if changed:
                event_id=event(cur,row,names[action],payload.get('comentario',''),action in ('enviar','aprobar','observar'))
                if confirmed:
                    cur.execute('''INSERT INTO sesion_confirmaciones (idevento,idpersona,revision_contenido,contenido_sha256,plantilla,pdf_sha256,docx_sha256,fecha)
                      VALUES (%s,%s,%s,%s,%s,%s,%s,UTC_TIMESTAMP())''',
                      (event_id,actor()['idpersona'],row['revision_contenido'],confirmed['contenido_sha256'],confirmed['plantilla'],confirmed['pdf_sha256'],confirmed['docx_sha256']))
        area_id,group_id=relations(cur,actor()['idpersona'] if action in ('crear','clonar') else row['idautor'],row['contenido'])
        cur.execute('UPDATE plansesion SET idarea=%s,idgrupo_escolar=%s WHERE idplan=%s',(area_id,group_id,row['idplan']))
        response={'codigo_sesion':row['codigo_sesion'],'curriculo':row['contenido'].get('curriculo'),'revision_contenido':row['revision_contenido'],'idplan':row['idplan'],'version':row['version'],'estado':row['estado'],'mensaje':'Cambios guardados.'}
        cur.execute('UPDATE sesion_operaciones SET respuesta=%s WHERE idactor=%s AND clave=%s',(json_text(response),actor()['idpersona'],key))
        commit_attempted = True
        conn.commit()
        return jsonify(response)
    except Exception:
        conn.rollback()
        # Un COMMIT incierto puede referenciar archivos; conservarlos en ese caso.
        # Antes de intentarlo, el rollback sí permite retirar los archivos nuevos.
        if not commit_attempted:
            try:
                if new_image: eliminar_imagen(new_image)
                for path in approval_paths:path.unlink(missing_ok=True)
            except OSError:
                current_app.logger.exception('No se pudo retirar un archivo de una operación cancelada')
        raise
    finally:
        cur.close();conn.close()

@sesiones_bp.get('/')
@sesiones_bp.get('/buscar')
@requiere_rol('docente','direccion')
def listing():
    conn=get_conn();cur=conn.cursor(dictionary=True)
    try:
        if actor()['rol']=='docente':
            cur.execute('SELECT * FROM plansesion WHERE idautor=%s ORDER BY idplan DESC',(actor()['idpersona'],))
        else:
            cur.execute("SELECT * FROM plansesion WHERE estado<>'Borrador' AND sesionjson IS NOT NULL ORDER BY idplan DESC")
        rows=cur.fetchall(); result=[]
        for raw in rows:
            row=visible(cur,raw); c=row['contenido']; teacher=c.get('docente',{})
            item={k:row[k] for k in ('idplan','estado','version','fechaenvio','codigo_sesion','version_contenido')}
            item.update({k:c.get(k,'') for k in ('tema','area','grado','seccion','fechasesion')})
            item['docente']=(teacher.get('nombres','')+' '+teacher.get('apellidos','')).strip()
            if any(request.args.get(k) and request.args[k].casefold() not in str(item.get(k,'')).casefold() for k in ('estado','docente','area','grado')):
                continue
            if request.args.get('q','').casefold() not in json_text(item).casefold():
                continue
            if request.args.get('desde') and item['fechasesion']<request.args['desde'] or request.args.get('hasta') and item['fechasesion']>request.args['hasta']:
                continue
            result.append(item)
        return jsonify(result)
    finally:
        cur.close();conn.close()

@sesiones_bp.get('/preferencias')
@requiere_rol('docente')
def preferences():
    conn=get_conn();cur=conn.cursor(dictionary=True)
    try:
        cur.execute('SELECT datos FROM preferencias_docente WHERE idpersona=%s',(actor()['idpersona'],));row=cur.fetchone()
        prefs=json.loads(row['datos']) if row else {'anio':school_year(),'grado':'','seccion':'','aula':''}
        prefs['area']='';prefs['anio']=school_year()
        groups=[g for g in assignments(cur,actor()['idpersona']) if g['anio']==prefs['anio']]
        if groups:
            prefs.update({k:groups[0][k] for k in ('anio','grado','seccion')})
        return jsonify(prefs)
    finally: cur.close();conn.close()

@sesiones_bp.post('/')
@requiere_rol('docente')
def create(): return mutate('crear')

@sesiones_bp.get('/<int:idplan>')
@requiere_rol('docente','direccion')
def detail(idplan): return jsonify(load(idplan))

@sesiones_bp.put('/<int:idplan>')
@requiere_rol('docente')
def save(idplan): return mutate('guardar',idplan)

@sesiones_bp.post('/<int:idplan>/clonar')
@requiere_rol('docente')
def clone(idplan): return mutate('clonar',idplan)

@sesiones_bp.post('/<int:idplan>/enviar')
@requiere_rol('docente')
def submit(idplan): return mutate('enviar',idplan)

@sesiones_bp.put('/<int:idplan>/observar')
@requiere_rol('direccion')
def observe(idplan): return mutate('observar',idplan)

@sesiones_bp.put('/<int:idplan>/aprobar')
@requiere_rol('direccion')
def approve(idplan): return mutate('aprobar',idplan)

@sesiones_bp.post('/<int:idplan>/imagenes')
@requiere_rol('docente')
def upload(idplan): return mutate('imagen',idplan)

@sesiones_bp.get('/<int:idplan>/imagenes/<name>')
@requiere_rol('docente','direccion')
def image(idplan,name):
    row=load(idplan)
    if name not in {i['id'] for i in row['contenido'].get('imagenes',[])}:
        raise NotFound()
    path=ruta_imagen(name)
    if not path or not path.is_file(): raise NotFound('La imagen no está disponible.')
    response=send_file(path);response.headers['Cache-Control']='private, no-store';return response

@sesiones_bp.get('/<int:idplan>/<format>')
@requiere_rol('docente','direccion')
def export(idplan,format):
    if format not in ('pdf','docx'): raise NotFound()
    from ..session_export import generate
    row=load(idplan)
    from ..approved_documents import archived
    saved=archived(row,format)
    response=send_file(io.BytesIO(saved if saved is not None else generate(row,format)),as_attachment=True,download_name=f'{row["codigo_sesion"]}_R{row["version_contenido"]}.{format}',
                      mimetype='application/pdf' if format=='pdf' else 'application/vnd.openxmlformats-officedocument.wordprocessingml.document')
    response.headers['Cache-Control']='private, no-store';return response

@sesiones_bp.get('/<int:idplan>/revision-previa')
@requiere_rol('docente')
def review_preview(idplan):
    row=load(idplan);editable(row)
    from ..session_review import ready,serializer
    from ..session_export import word,convert_pdf,TEMPLATE_VERSION
    ready(row['contenido'])
    from ..teacher_signature import for_document
    teacher_stamp=for_document(row)
    doc=word(row);pdf=convert_pdf(doc)
    claims={'idplan':idplan,'idpersona':actor()['idpersona'],'revision':row['revision_contenido'],
            'contenido_sha256':content_digest(row['contenido']),'plantilla':TEMPLATE_VERSION,
            'pdf_sha256':hashlib.sha256(pdf).hexdigest(),'docx_sha256':hashlib.sha256(doc).hexdigest(),
            'firma_docente':teacher_stamp}
    response=send_file(io.BytesIO(pdf),mimetype='application/pdf')
    response.headers['X-SISPLAN-Confirmacion']=serializer().dumps(claims)
    response.headers['X-SISPLAN-Revision']=str(row['revision_contenido'])
    response.headers['X-SISPLAN-Version']=str(row['version'])
    response.headers['X-SISPLAN-Codigo']=row['codigo_sesion']
    return response

@sesiones_bp.get('/catalogos')
@requiere_rol('docente','direccion')
def school_catalogs():
    conn=get_conn();cur=conn.cursor(dictionary=True)
    try:return jsonify({'areas':AREAS,'grupos':assignments(cur,actor()['idpersona']),
                        'perfil':{k:actor()[k] for k in ('usuario','nombres','apellidos','rol')}})
    finally:cur.close();conn.close()

@sesiones_bp.post('/<int:idplan>/reutilizar')
@requiere_rol('docente')
def reuse(idplan): return mutate('reutilizar',idplan)
