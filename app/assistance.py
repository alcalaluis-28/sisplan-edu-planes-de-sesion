"""Autocompletado explícito con contexto mínimo, cuotas y propuestas independientes."""
import hashlib,http.client,json,re,socket,ssl,time,uuid
from datetime import datetime
from pathlib import Path
from flask import current_app
from werkzeug.exceptions import BadRequest,Conflict,ServiceUnavailable,TooManyRequests
from .db_mysql import get_conn
from .time_display import LIMA
from .rich_content import RICH_FIELDS
from .session_identity import content_digest

VERSION='autocompletar-sesion-v2'
ERROR_CODES=frozenset(('credenciales','solicitud_rechazada','modelo_no_disponible','cuota_proveedor','contenido_bloqueado','configuracion','proveedor','proveedor_temporal','conexion','certificado','dns'))

class ProviderError(RuntimeError):
    """Código público seguro; nunca incorpora el cuerpo o la clave de Google."""
    def __init__(self,code,status):
        super().__init__(code)
        self.http_status=status

def error_code(exc):
    if isinstance(exc,(TimeoutError,socket.timeout)):return 'tiempo_agotado'
    if isinstance(exc,ssl.SSLError):return 'certificado'
    if isinstance(exc,socket.gaierror):return 'dns'
    if isinstance(exc,(FileNotFoundError,PermissionError)):return 'configuracion'
    if isinstance(exc,(ConnectionError,OSError,http.client.HTTPException)):return 'conexion'
    if isinstance(exc,RuntimeError) and str(exc) in ERROR_CODES:return str(exc)
    return 'respuesta_no_valida'
TIMES=('tiempo_inicio','tiempo_desarrollo','tiempo_cierre')
FIELDS=('proposito','criterios','evidencia','instrumento','enfoque','acciones','preparacion','materiales','inicio','desarrollo','cierre','recursos_inicio','recursos_desarrollo','recursos_cierre')+TIMES
CONTEXT=('tema','area','grado','duracion')
def dumps(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def sha(v):return hashlib.sha256(dumps(v).encode()).hexdigest()
def parse(v):return json.loads(v) if isinstance(v,str) else v
def context(content):
    data={k:content.get(k,'') for k in CONTEXT}
    if any(not data[k] for k in CONTEXT) or not str(data['duracion']).isdigit() or not 1<=int(data['duracion'])<=1440:raise BadRequest('Completa título, área, grado y duración total antes de usar IA.')
    selected=(content.get('curriculo') or {}).get('selecciones',[])
    main=[s for s in selected if not s.get('transversal')]
    if not main or any(not s.get('capacidades') or not s.get('desempenos') for s in main):raise BadRequest('Selecciona competencias, capacidades y desempeños del catálogo antes de solicitar propuestas.')
    if any(s.get('area')!=data['area'] or str(s.get('grado'))!=str(data['grado']) for s in main):raise BadRequest('La selección curricular no corresponde al área y grado.')
    trans=[s for s in selected if s.get('transversal')]
    if not trans or any(not s.get('desempenos') or str(s.get('grado'))!=str(data['grado']) for s in trans):raise BadRequest('Selecciona una competencia transversal y sus desempeños para el grado antes de usar IA.')
    data['curriculo']={'version':content['curriculo'].get('version'),'estado':content['curriculo'].get('estado'),'selecciones':[
        {'competencia':s['competencia'],'transversal':bool(s.get('transversal')),'capacidades':[r['texto'] for r in s.get('capacidades',[])],'desempenos':[r['texto'] for r in s.get('desempenos',[])]} for s in selected]}
    if len(dumps(data).encode())>24000:raise BadRequest('La selección curricular es demasiado extensa para una solicitud; reduce los aprendizajes elegidos.')
    return data
def field_hash(content,key):
    value=content.get(key,'');blocks=content.get('bloques',{}).get(key)
    # Quill crea un párrafo vacío al guardar. Eso no es una edición del campo.
    if not value.strip() and not any(b.get('type')=='image' for b in blocks or []):value,blocks='',None
    return sha([value,blocks])
def configured():
    c=current_app.config
    return bool(c['AI_ENABLED'] and c['AI_API_KEY'].strip() and re.fullmatch(r'gemini-[A-Za-z0-9._-]{1,90}',c['AI_MODEL']) and c['AI_PROVIDER']=='gemini')
def limits():
    return max(1,int(current_app.config['AI_DAILY_LIMIT_PER_USER'])),max(1,int(current_app.config['AI_MONTHLY_LIMIT_PER_USER']))
def status(person):
    now=datetime.now(LIMA);day,month=now.strftime('%Y-%m-%d'),now.strftime('%Y-%m');conn=get_conn();cur=conn.cursor(dictionary=True)
    try:
        cur.execute('SELECT COUNT(*) AS n FROM ia_solicitudes WHERE idpersona=%s AND dia=%s',(person,day));used=cur.fetchone()['n']
        cur.execute('SELECT COUNT(*) AS n FROM ia_solicitudes WHERE idpersona=%s AND mes=%s',(person,month));monthly=cur.fetchone()['n']
    finally:cur.close();conn.close()
    daily,total=limits()
    return dict(configurada=configured(),proveedor=current_app.config['AI_PROVIDER'],modelo=current_app.config['AI_MODEL'],prompt_version=VERSION,limite_diario=daily,usadas_hoy=used,limite_mensual=total,usadas_mes=monthly,ambito_mensual='docente',zona_horaria='America/Lima',campos=list(FIELDS),mensaje='Revisa las propuestas de IA antes de enviar la sesión.' if configured() else 'Configura AI_API_KEY y AI_ENABLED en el .env privado y recrea el backend. La edición manual sigue disponible.')
def validate_response(raw,requested,duration):
    if not isinstance(raw,dict) or set(raw)!= {'campos'} or not isinstance(raw['campos'],dict) or set(raw['campos'])!=set(requested):raise ValueError('estructura')
    result=raw['campos']
    for k,v in result.items():
        if not isinstance(v,str) or not v.strip() or len(v)>(12000 if k in ('inicio','desarrollo','cierre') else 6000) or re.search(r'<[^>]*>|[\x00-\x08\x0b\x0c\x0e-\x1f]',v):raise ValueError('contenido')
        result[k]=v.strip()
    if any(k in result for k in TIMES):
        if not all(k in result and re.fullmatch(r'[1-9][0-9]{0,3}',result[k]) for k in TIMES) or sum(int(result[k]) for k in TIMES)!=int(duration):raise ValueError('tiempos')
    return result

def gemini_response(parsed,requested,duration):
    """Leer solo la salida final de texto; nunca guardar pensamientos o herramientas."""
    if not isinstance(parsed,dict):raise ValueError('estructura_proveedor')
    if parsed.get('promptFeedback',{}).get('blockReason') not in (None,'BLOCK_REASON_UNSPECIFIED'):
        raise RuntimeError('contenido_bloqueado')
    candidates=parsed.get('candidates',[])
    if not isinstance(candidates,list) or len(candidates)!=1:raise ValueError('respuesta_vacia')
    candidate=candidates[0]
    if candidate.get('finishReason') in ('SAFETY','BLOCKLIST','PROHIBITED_CONTENT','SPII'):raise RuntimeError('contenido_bloqueado')
    if candidate.get('finishReason')!='STOP':raise ValueError('respuesta_incompleta')
    parts=candidate.get('content',{}).get('parts',[]);texts=[]
    if not isinstance(parts,list):raise ValueError('partes_invalidas')
    for part in parts:
        if not isinstance(part,dict):raise ValueError('parte_invalida')
        if part.get('thought') is True:continue
        if not isinstance(part.get('text'),str) or set(part)-{'text','thought','thoughtSignature'}:raise ValueError('salida_no_textual')
        texts.append(part['text'])
    from .assistance_sections import flatten
    result=validate_response(flatten(json.loads(''.join(texts)),requested),requested,duration)
    raw_usage=parsed.get('usageMetadata',{});usage={}
    for key,target in (('promptTokenCount','prompt_tokens'),('candidatesTokenCount','completion_tokens'),('totalTokenCount','total_tokens'),('thoughtsTokenCount','thinking_tokens')):
        value=raw_usage.get(key)
        if type(value) is int and value>=0:usage[target]=value
    return result,usage

def provider_call(data,requested):
    """Gemini REST: clave en cabecera, host fijo y ninguna herramienta externa."""
    cfg=current_app.config;timeout=max(5,min(60,int(cfg['AI_TIMEOUT_SECONDS'])));deadline=time.monotonic()+timeout
    if cfg['AI_PROVIDER']!='gemini' or not re.fullmatch(r'gemini-[A-Za-z0-9._-]{1,90}',cfg['AI_MODEL']):raise RuntimeError('configuracion')
    prompt=(Path(__file__).parent/'prompts/autocompletar_sesion_v2.txt').read_text(encoding='utf-8')
    from .assistance_sections import schema as field_schema
    schema={'type':'object','properties':{'campos':{'type':'object','properties':{k:field_schema(k) for k in requested},'required':list(requested),'additionalProperties':False}},'required':['campos'],'additionalProperties':False}
    generation={'maxOutputTokens':max(1,min(5000,int(cfg['AI_MAX_OUTPUT_TOKENS']))),'candidateCount':1,
                'responseFormat':{'text':{'mimeType':'APPLICATION_JSON','schema':schema}}}
    if cfg['AI_MODEL'].startswith('gemini-3'):
        generation['thinkingConfig']={'thinkingLevel':'MINIMAL' if cfg['AI_MODEL'].startswith(('gemini-3.5-flash-lite','gemini-3.1-flash-lite','gemini-3.6-flash')) else 'LOW','includeThoughts':False}
    payload={'systemInstruction':{'parts':[{'text':prompt}]},'contents':[{'role':'user','parts':[{'text':dumps(dict(contexto=data,campos_solicitados=requested))}]}],'generationConfig':generation}
    connection=http.client.HTTPSConnection('generativelanguage.googleapis.com',timeout=timeout)
    try:
        connection.request('POST','/v1beta/models/'+cfg['AI_MODEL']+':generateContent',body=dumps(payload).encode(),headers={'x-goog-api-key':cfg['AI_API_KEY'],'Content-Type':'application/json'})
        network_socket=connection.sock;response=connection.getresponse()
        if response.status!=200:
            code={400:'solicitud_rechazada',401:'credenciales',403:'credenciales',404:'modelo_no_disponible',429:'cuota_proveedor'}.get(response.status,'proveedor_temporal' if response.status in (408,500,502,503,504) else 'proveedor')
            raise ProviderError(code,response.status)
        chunks=[];size=0
        while True:
            remaining=deadline-time.monotonic()
            if remaining<=0:raise TimeoutError()
            if network_socket:network_socket.settimeout(remaining)
            chunk=response.read1(16384)
            if not chunk:break
            size+=len(chunk)
            if size>131072:raise ValueError('respuesta_grande')
            chunks.append(chunk)
        return gemini_response(json.loads(b''.join(chunks)),requested,data['duracion'])
    finally:connection.close()

def applicability(row,content):
    """Informar conflictos antes de ofrecer aplicar una propuesta recuperada."""
    try:compatible=sha(context(content))==row['contexto_sha256']
    except BadRequest:compatible=False
    offered=parse(row.get('propuestas')) or {};base=parse(row['campos_base'])
    if any(field_hash(content,k)!=h for k,h in base.get('_referencias_pedagogicas',{}).items()):compatible=False
    done={k for record in parse(row['aceptaciones']) for k in record['campos']}
    pending=[k for k in offered if k not in done]
    available=[k for k in pending if compatible and base.get(k)==field_hash(content,k)]
    if any(k in pending for k in TIMES) and not all(k in available for k in TIMES):
        available=[k for k in available if k not in TIMES]
    return dict(contexto_vigente=compatible,campos_aplicables=available,
                campos_modificados=[k for k in pending if k not in available])

def public(row,content=None):
    from .time_display import utc_iso
    result=dict(idsolicitud=row['idsolicitud'],idplan=row['idplan'],revision_base=row['revision_base'],estado=row['estado'],proveedor=row['proveedor'],modelo=row['modelo'],prompt_version=row['prompt_version'],fecha=utc_iso(row['creado']),campos=parse(row.get('propuestas')) or {},error=row.get('error_codigo'),aceptaciones=parse(row['aceptaciones']))
    if content is not None:result.update(applicability(row,content))
    return result
def generate(row,person,payload,key):
    # Recuperar antes de recalcular campos vacíos: la sesión puede haber cambiado
    # después de una respuesta perdida, pero el reintento no debe volver a cobrar.
    if not re.fullmatch(r'[A-Za-z0-9_-]{8,80}',key):raise BadRequest('Falta Idempotency-Key válida.')
    fingerprint=sha([row['idplan'],payload]);lookup=get_conn();reader=lookup.cursor(dictionary=True)
    try:
        reader.execute('SELECT * FROM ia_solicitudes WHERE idpersona=%s AND clave=%s',(person,key));prior=reader.fetchone()
        if prior:
            if prior['huella']!=fingerprint:raise Conflict('La clave de solicitud ya se usó con otros datos.')
            return public(prior)
    finally:reader.close();lookup.close()
    data=context(row['contenido']);mode=payload.get('modo','vacios');requested=payload.get('campos',list(FIELDS))
    if mode not in ('vacios','seleccionados') or not isinstance(requested,list) or not requested or any(k not in FIELDS for k in requested) or len(set(requested))!=len(requested):raise BadRequest('Selecciona campos válidos para proponer.')
    if mode=='vacios':requested=[k for k in requested if not row['contenido'].get(k,'').strip()]
    if any(k in requested for k in TIMES) and not all(k in requested for k in TIMES):requested=[k for k in requested if k not in TIMES]
    if not requested:raise BadRequest('No hay campos vacíos seleccionados. Usa proponer cambios si quieres revisar un campo ya escrito.')
    if any(k in requested for k in TIMES) and int(data['duracion'])<3:raise BadRequest('Los tres momentos necesitan al menos tres minutos en total.')
    conn=get_conn();cur=conn.cursor(dictionary=True)
    try:
        cur.execute('SELECT id FROM ia_control WHERE id=1 FOR UPDATE');cur.fetchone()
        cur.execute('SELECT * FROM ia_solicitudes WHERE idpersona=%s AND clave=%s',(person,key));prior=cur.fetchone()
        if prior:
            if prior['huella']!=fingerprint:raise Conflict('La clave de solicitud ya se usó con otros datos.')
            conn.commit();return public(prior)
        if not configured():raise ServiceUnavailable('La IA aún no está configurada. Puedes seguir completando la sesión manualmente.')
        if payload.get('revision')!=row['revision_contenido']:raise Conflict('Guarda y recarga la sesión antes de solicitar propuestas.')
        now=datetime.now(LIMA);day,month=now.strftime('%Y-%m-%d'),now.strftime('%Y-%m');daily,total=limits()
        cur.execute('SELECT COUNT(*) AS n FROM ia_solicitudes WHERE idpersona=%s AND dia=%s',(person,day));used=cur.fetchone()['n']
        cur.execute('SELECT COUNT(*) AS n FROM ia_solicitudes WHERE idpersona=%s AND mes=%s',(person,month));monthly=cur.fetchone()['n']
        if used>=daily:raise TooManyRequests(f'Alcanzaste tus {daily} solicitudes de IA de hoy. La cuota diaria se renueva a medianoche de Lima; puedes continuar manualmente.')
        if monthly>=total:raise TooManyRequests(f'Alcanzaste tus {total} solicitudes de IA de este mes. La cuota se renueva al comenzar el próximo mes en Lima; puedes continuar manualmente.')
        ident=str(uuid.uuid4());base={k:field_hash(row['contenido'],k) for k in requested};cfg=current_app.config
        if any(k in requested for k in ('inicio','desarrollo','cierre')):
            base['_referencias_pedagogicas']={k:field_hash(row['contenido'],k) for k in ('proposito','criterios') if k not in requested}
        cur.execute('''INSERT INTO ia_solicitudes (idsolicitud,idpersona,idplan,clave,huella,revision_base,contexto_sha256,campos_base,proveedor,modelo,prompt_version,estado,dia,mes,creado,aceptaciones)
          VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'generando',%s,%s,UTC_TIMESTAMP(),'[]')''',(ident,person,row['idplan'],key,fingerprint,row['revision_contenido'],sha(data),dumps(base),cfg['AI_PROVIDER'],cfg['AI_MODEL'],VERSION,day,month));conn.commit()
        # No retener una conexión del pool durante los segundos de espera de IA.
        cur.close();conn.close();cur=None;conn=None
        try:
            provider_data=dict(data)
            if any(k in requested for k in ('inicio','desarrollo','cierre')):
                references={k:row['contenido'].get(k,'')[:6000] for k in ('proposito','criterios') if k not in requested}
                if references:provider_data['referencias_pedagogicas']=references
            proposals,usage=provider_call(provider_data,requested);state='lista';error=None
        except Exception as exc:
            # Nunca devolver cuerpo HTTP ni claves del proveedor al cliente o log.
            proposals=None;usage=None;state='fallida';error=error_code(exc)
        conn=get_conn();cur=conn.cursor(dictionary=True)
        if proposals is not None and getattr(proposals,'titles',None):base['_titulos_propuestos']=proposals.titles
        cur.execute('UPDATE ia_solicitudes SET propuestas=%s,uso=%s,estado=%s,error_codigo=%s,campos_base=%s WHERE idsolicitud=%s',(dumps(proposals),dumps(usage),state,error,dumps(base),ident));conn.commit()
        cur.execute('SELECT * FROM ia_solicitudes WHERE idsolicitud=%s',(ident,));return public(cur.fetchone())
    except Exception:
        if conn:conn.rollback()
        raise
    finally:
        if cur:cur.close()
        if conn:conn.close()

def apply(cur,row,payload,person):
    cur.execute('SELECT * FROM ia_solicitudes WHERE idsolicitud=%s AND idpersona=%s AND idplan=%s FOR UPDATE',(payload.get('idsolicitud'),person,row['idplan']));proposal=cur.fetchone()
    if not proposal or proposal['estado']!='lista':raise BadRequest('La propuesta no está disponible.')
    changes=payload.get('campos');offered=parse(proposal['propuestas']);base=parse(proposal['campos_base']);content=row['contenido']
    if any(field_hash(content,k)!=h for k,h in base.get('_referencias_pedagogicas',{}).items()):
        raise Conflict('Cambió el propósito o los criterios utilizados para generar los momentos. Solicita otra propuesta.')
    if not isinstance(changes,dict) or not changes or any(k not in offered for k in changes):raise BadRequest('Selecciona campos de esta propuesta.')
    if sha(context(content))!=proposal['contexto_sha256']:raise Conflict('Cambió el título, área, grado, duración o catálogo. Solicita una propuesta nueva para este contexto.')
    accepted=parse(proposal['aceptaciones']);done={k for record in accepted for k in record['campos']}
    for k in changes:
        if k in done:raise Conflict('Este campo ya fue aceptado.')
        if base[k]!=field_hash(content,k):raise Conflict('El campo cambió mientras se generaba la propuesta. Conservamos tu texto; puedes copiar manualmente lo que necesites.')
    try:changes=validate_response({'campos':changes},list(changes),content['duracion'])
    except ValueError:raise BadRequest('La propuesta editada contiene texto inválido o tiempos incoherentes. Revisa los campos antes de aceptar.')
    before=content_digest(content)
    for k,v in changes.items():
        content[k]=v
        if k in RICH_FIELDS:
            from .assistance_sections import formatted,retain_images
            from .rich_content import blocks_for,plain
            blocks=retain_images(formatted(k,v,base.get('_titulos_propuestos',{}).get(k)),blocks_for(content,k))
            content.setdefault('bloques',{})[k]=blocks
            content[k]=plain(blocks).strip()
    accepted.append({'fecha':datetime.now(LIMA).isoformat(timespec='seconds'),'campos':list(changes),'revision_base':proposal['revision_base'],'revision_aplicada':row['revision_contenido']+int(before!=content_digest(content))})
    cur.execute('UPDATE ia_solicitudes SET aceptaciones=%s WHERE idsolicitud=%s',(dumps(accepted),proposal['idsolicitud']))
    return list(changes)
