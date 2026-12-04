"""Consulta y administración de accesos docentes por Dirección."""

from flask import Blueprint, jsonify, request
from mysql.connector import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.exceptions import BadRequest, Conflict, NotFound
from ..auth import DEMO_USERS, DIRECTOR_USERNAME, PASSWORD_ERROR, _clave_intento, requiere_rol, valid_password
from ..db_mysql import get_conn
from ..school import assignments, roster_accounts
from ..time_display import utc_iso
from .reportes import page_args
usuarios_bp=Blueprint('usuarios',__name__)


@usuarios_bp.get('/')
@requiere_rol('direccion')
def listing():
    p,size=page_args();q=request.args.get('q','').strip().casefold();year=request.args.get('anio','');role=request.args.get('rol','');state=request.args.get('estado','')
    if len(q)>200 or role not in ('','docente','direccion') or state not in ('','activo','inactivo','sin cuenta'):raise BadRequest('Filtro inválido.')
    conn=get_conn();cur=conn.cursor(dictionary=True)
    try:
        roster = roster_accounts(cur)
        cur.execute('''SELECT p.idpersona,p.nombres,p.apellidos,c.usuario,c.rol,c.estado
            FROM personas p LEFT JOIN credenciales c ON c.idpersona=p.idpersona
            WHERE (c.usuario IS NULL OR c.usuario NOT IN (%s,%s,%s,%s,%s))
              AND (c.rol IS NULL OR c.rol <> 'direccion' OR c.usuario = %s)
            ORDER BY p.apellidos,p.nombres''', (*DEMO_USERS, DIRECTOR_USERNAME))
        raw=cur.fetchall();rows=[]
        for r in raw:
            r['gestionable'] = r['idpersona'] in roster and r['rol'] in (None, 'docente')
            if r['gestionable'] and not r['usuario']:
                r['usuario_sugerido'] = roster[r['idpersona']]
            r['nombre']=(r.pop('nombres')+' '+r.pop('apellidos')).strip();r['estado']=r['estado'] or 'sin cuenta';r['rol']=r['rol'] or ('docente' if r['gestionable'] else 'sin cuenta');r['grupos']=assignments(cur,r['idpersona'])
            r['grupos']=[{k:g[k] for k in ('anio','grado','seccion')} for g in r['grupos']]
            if q not in r['nombre'].casefold() or role and r['rol']!=role or state and r['estado']!=state:continue
            if year and not any(str(g['anio'])==year for g in r['grupos']):continue
            rows.append(r)
        return jsonify(items=rows[(p-1)*size:p*size],total=len(rows),pagina=p,tamano=size,paginas=(len(rows)+size-1)//size)
    finally:cur.close();conn.close()


@usuarios_bp.get('/<int:person>/historial')
@requiere_rol('direccion')
def history(person):
    conn = get_conn()
    cur = conn.cursor(dictionary=True)
    try:
        if person not in roster_accounts(cur):
            raise NotFound('El docente no figura en el padrón.')
        cur.execute('''SELECT e.accion,e.usuario,e.fecha,CONCAT(p.nombres,' ',p.apellidos) AS actor
            FROM cuenta_eventos e JOIN personas p ON p.idpersona=e.idactor
            WHERE e.iddocente=%s ORDER BY e.id DESC LIMIT 50''', (person,))
        return jsonify(items=[{**row, 'fecha': utc_iso(row['fecha'])} for row in cur.fetchall()])
    finally:
        cur.close()
        conn.close()


@usuarios_bp.post('/<int:person>/<action>')
@requiere_rol('direccion')
def manage(person, action):
    if action not in ('crear', 'activar', 'desactivar', 'restablecer'):
        raise NotFound()
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise BadRequest('Envía los datos de la operación.')
    password = data.get('clave_temporal')
    if action in ('crear', 'restablecer') and not valid_password(password):
        raise BadRequest(PASSWORD_ERROR)
    conn = get_conn()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute('SELECT idpersona FROM personas WHERE idpersona=%s FOR UPDATE', (person,))
        if not cur.fetchone():
            raise NotFound('El docente no figura en el padrón.')
        username = roster_accounts(cur).get(person)
        if not username:
            raise NotFound('El docente no figura en el padrón.')
        cur.execute('''SELECT idcredencial,usuario,rol,estado,clave_hash,requiere_cambio
            FROM credenciales WHERE idpersona=%s FOR UPDATE''', (person,))
        accounts = cur.fetchall()
        account = accounts[0] if len(accounts) == 1 else None
        if len(accounts) > 1 or (account and (account['rol'] != 'docente' or account['usuario'].casefold() in DEMO_USERS)):
            raise Conflict('Esta identidad requiere revisión mediante el procedimiento técnico.')
        if action == 'crear':
            if account:
                raise Conflict('El docente ya tiene cuenta.')
            cur.execute('''INSERT INTO credenciales (idpersona,usuario,clave_hash,rol,estado,requiere_cambio)
                VALUES (%s,%s,%s,'docente','activo',TRUE)''', (person, username, generate_password_hash(password)))
        else:
            if not account:
                raise Conflict('Crea la cuenta del docente primero.')
            username = account['usuario']
            if data.get('usuario') != username:
                raise Conflict('La cuenta cambió. Actualiza la lista antes de continuar.')
            if action == 'restablecer':
                if check_password_hash(account['clave_hash'], password):
                    if account['requiere_cambio']:
                        return jsonify(mensaje='La contraseña temporal ya está asignada.')
                    raise BadRequest('Elige una contraseña temporal diferente de la actual.')
                cur.execute('''UPDATE credenciales SET clave_hash=%s,requiere_cambio=TRUE,
                    auth_version=auth_version+1 WHERE idcredencial=%s''',
                    (generate_password_hash(password), account['idcredencial']))
            else:
                state = 'activo' if action == 'activar' else 'inactivo'
                if account['estado'] == state:
                    return jsonify(mensaje='La cuenta ya se encuentra en el estado solicitado.')
                cur.execute('UPDATE credenciales SET estado=%s, auth_version=auth_version+1 WHERE idcredencial=%s',
                            (state, account['idcredencial']))
        if action != 'desactivar':
            cur.execute('DELETE FROM intentos_login WHERE clave=%s', (_clave_intento(username),))
        cur.execute('''INSERT INTO cuenta_eventos(idactor,iddocente,usuario,accion,fecha)
            VALUES (%s,%s,%s,%s,UTC_TIMESTAMP())''', (request.usuario_actual['idpersona'], person, username, action))
        conn.commit()
        return jsonify(mensaje='Acción registrada.', usuario=username)
    except IntegrityError as exc:
        raise Conflict('El nombre de usuario ya está asignado. Solicita una revisión técnica.') from exc
    finally:
        conn.rollback()
        cur.close()
        conn.close()
