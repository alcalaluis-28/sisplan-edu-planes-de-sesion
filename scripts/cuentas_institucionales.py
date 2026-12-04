"""Preparación y activación local, con contraseñas temporales mostradas una sola vez."""
import argparse,hashlib,json,secrets,sys
from pathlib import Path
from flask import Flask
from werkzeug.security import generate_password_hash
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app.auth import DIRECTOR_USERNAME
from app.config import Config
from app.db_mysql import init_mysql,get_conn
from app.director_signature import PRIVATE,IMAGE,CONFIG
from app.private_storage import private_directory, private_output

ROOT=Path(__file__).resolve().parents[1]
ROSTER = []
DIRECTOR = {}

def director_identity():
    identity = json.loads((PRIVATE / 'identidad_direccion.json').read_text(encoding='utf-8'))
    fields = ('clave', 'nombres', 'apellidos', 'fuente')
    if not isinstance(identity, dict) or any(
        not isinstance(identity.get(field), str) or not identity[field].strip() for field in fields
    ):
        raise RuntimeError('Complete clave, nombres, apellidos y fuente en identidad_direccion.json.')
    return {**{field: identity[field].strip() for field in fields}, 'usuario': DIRECTOR_USERNAME}


parser=argparse.ArgumentParser(description='Cuentas institucionales; ninguna contraseña se guarda en archivos.')
sub=parser.add_subparsers(dest='command',required=True)
p=sub.add_parser('preparar',help='Mostrar altas previstas o aplicarlas como inactivas');p.add_argument('--aplicar',action='store_true')
sub.add_parser('listar',help='Mostrar estado de las cuentas institucionales')
for action in ('activar','desactivar','restablecer'):
    p=sub.add_parser(action)
    p.add_argument('usuario',help='Usuario exacto mostrado por listar')

def planned():
    return [dict(r,rol='docente',fuente='Padr?n institucional') for r in ROSTER]+[dict(DIRECTOR,rol='direccion')]

def bind_signature(person):
    if not IMAGE.is_file():raise RuntimeError('Falta private/firma_director.png.')
    digest=hashlib.sha256(IMAGE.read_bytes()).hexdigest()
    private_directory(PRIVATE)
    config={'idpersona':person,'usuario':DIRECTOR['usuario'],'nombre':DIRECTOR['nombres']+' '+DIRECTOR['apellidos'],'firma_sha256':digest}
    if CONFIG.is_file():
        existing=json.loads(CONFIG.read_text(encoding='utf-8'))
        if existing!=config:raise RuntimeError('Existe un vínculo de firma diferente. Revise private/director_config.json antes de cambiarlo.')
        return
    path=CONFIG.with_suffix('.tmp')
    with private_output(path) as stream:stream.write(json.dumps(config,ensure_ascii=False,indent=2).encode('utf-8'))
    path.replace(CONFIG)

def prepare(apply):
    conn=get_conn();cur=conn.cursor(dictionary=True)
    try:
        for entry in planned():
            cur.execute('SELECT idpersona FROM padron_importado WHERE clave=%s',(entry['clave'],));found=cur.fetchone()
            person=found['idpersona'] if found else None
            if entry['rol']=='docente' and not person:
                raise RuntimeError('Importe primero el padrón de docentes: '+entry['clave'])
            if person:
                cur.execute('SELECT nombres,apellidos FROM personas WHERE idpersona=%s',(person,))
                identity=cur.fetchone()
                if not identity or identity['nombres']!=entry['nombres'] or identity['apellidos']!=entry['apellidos']:
                    raise RuntimeError('La identidad del padrón no coincide: '+entry['clave'])
            # El director homónimo del SQL inicial tiene datos de ejemplo.
            # Se crea una identidad nueva, sin información personal inventada.
            cur.execute('SELECT idpersona,usuario,rol,estado FROM credenciales WHERE usuario=%s',(entry['usuario'],));occupied=cur.fetchone()
            if occupied and (not person or occupied['idpersona']!=person):
                raise RuntimeError('Usuario ya vinculado a otra identidad: '+entry['usuario'])
            existing=None
            if person:
                cur.execute('SELECT idpersona,usuario,rol,estado FROM credenciales WHERE idpersona=%s',(person,));accounts=cur.fetchall()
                if len(accounts)>1:raise RuntimeError('Más de una cuenta para la identidad: '+entry['clave'])
                existing=accounts[0] if accounts else None
            if existing and (existing['rol']!=entry['rol'] or existing['usuario'] not in (entry['usuario'],entry.get('usuario_anterior'))):
                raise RuntimeError('Cuenta existente no reconocida; revise antes de migrar: '+entry['clave'])
            label='existente '+existing['estado'] if existing else 'crear inactiva'
            if existing and existing['usuario']!=entry['usuario']:label='renombrar '+existing['usuario']+'; conservar clave, estado y permisos'
            print(entry['usuario'],entry['nombres'],entry['apellidos'],'→',label)
            if not apply:continue
            if not person:
                cur.execute('INSERT INTO personas(nombres,apellidos) VALUES (%s,%s)',(entry['nombres'],entry['apellidos']))
                person=cur.lastrowid
                cur.execute('INSERT INTO administrativos(idpersona) VALUES (%s)',(person,))
                cur.execute('INSERT INTO padron_importado(clave,idpersona,fuente) VALUES (%s,%s,%s)',(entry['clave'],person,entry['fuente']))
            if existing and existing['usuario']!=entry['usuario']:
                cur.execute('UPDATE credenciales SET usuario=%s WHERE idpersona=%s AND usuario=%s',(entry['usuario'],person,existing['usuario']))
            if not existing:
                # La clave aleatoria inicial nunca se comunica; activar genera otra nueva.
                cur.execute('''INSERT INTO credenciales(idpersona,usuario,clave_hash,rol,estado,requiere_cambio)
                               VALUES (%s,%s,%s,%s,'inactivo',TRUE)''',
                            (person,entry['usuario'],generate_password_hash(secrets.token_urlsafe(18)),entry['rol']))
            if entry['rol']=='direccion':director_id=person
        if apply:
            conn.commit()
            bind_signature(director_id)
            print('Padrón preparado:',len(planned()),'cuentas. Se conservan claves y estados previos; las altas nuevas quedan inactivas.')
        else:
            conn.rollback();print('Vista previa; ninguna cuenta fue modificada. Use preparar --aplicar.')
    except Exception:
        conn.rollback();raise
    finally:cur.close();conn.close()

def institutional_user(cur,username,lock=False):
    keys={e['usuario'] for e in planned()}
    if username not in keys:raise RuntimeError('El usuario no figura en el padrón institucional.')
    cur.execute('''SELECT c.*,p.nombres,p.apellidos FROM credenciales c JOIN personas p USING(idpersona)
                   WHERE c.usuario=%s'''+(' FOR UPDATE' if lock else ''),(username,))
    row=cur.fetchone()
    if not row:raise RuntimeError('Primero ejecute preparar --aplicar.')
    expected=next(e for e in planned() if e['usuario']==username)
    if (row['rol']!=expected['rol'] or row['nombres']!=expected['nombres'] or row['apellidos']!=expected['apellidos']):
        raise RuntimeError('La identidad o el rol no coinciden con el padrón. Revise antes de continuar.')
    return row

def list_accounts():
    conn=get_conn();cur=conn.cursor(dictionary=True)
    try:
        for e in planned():
            try:r=institutional_user(cur,e['usuario']);state=r['estado'];need='sí' if r['requiere_cambio'] else 'no'
            except RuntimeError:state='sin preparar';need='—'
            print(e['usuario'],'|',e['nombres'],e['apellidos'],'|',state,'| cambio de clave:',need)
    finally:cur.close();conn.close()

def change_account(action,username):
    if action in ('activar','restablecer') and not sys.stdout.isatty():
        raise RuntimeError('Ejecute este comando en una terminal interactiva para mostrar la clave temporal solo allí.')
    conn=get_conn();cur=conn.cursor(dictionary=True)
    try:
        row=institutional_user(cur,username,lock=True)
        if action=='activar':
            if row['estado']=='activo':raise RuntimeError('Ya está activa. Use restablecer para una nueva clave.')
            if username==DIRECTOR['usuario'] and not CONFIG.is_file():raise RuntimeError('Falta configurar la firma institucional.')
        if action=='restablecer' and row['estado']!='activo':raise RuntimeError('La cuenta está inactiva. Use activar.')
        if action=='desactivar':
            cur.execute("UPDATE credenciales SET estado='inactivo',auth_version=auth_version+1 WHERE idcredencial=%s",(row['idcredencial'],))
            conn.commit();print('Cuenta desactivada y sesiones anteriores revocadas:',username);return
        password=secrets.token_urlsafe(18)
        cur.execute("UPDATE credenciales SET clave_hash=%s,estado='activo',requiere_cambio=TRUE,auth_version=auth_version+1 WHERE idcredencial=%s",
                    (generate_password_hash(password),row['idcredencial']))
        conn.commit()
        print('Usuario:',username)
        print('Clave temporal (mostrar una sola vez al titular):',password)
        print('Debe cambiarla al iniciar sesión. La clave no se guardó en un archivo.')
    except Exception:
        conn.rollback();raise
    finally:cur.close();conn.close()

if __name__=='__main__':
    args=parser.parse_args()
    app=Flask(__name__);app.config.from_object(Config);init_mysql(app)
    try:
        ROSTER = json.loads((ROOT / 'data/padron_primaria_2026.json').read_text(encoding='utf-8'))['docentes']
        DIRECTOR = director_identity()
        if args.command=='preparar':prepare(args.aplicar)
        elif args.command=='listar':list_accounts()
        else:change_account(args.command,args.usuario)
    except (RuntimeError, OSError, ValueError, KeyError) as error:parser.exit(2,str(error)+'\n')
