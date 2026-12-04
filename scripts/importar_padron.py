"""Sin --aplicar solo muestra coincidencias. No crea credenciales reales."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from flask import Flask
from app.config import Config
from app.db_mysql import init_mysql,get_conn
parser=argparse.ArgumentParser();parser.add_argument('--aplicar',action='store_true');args=parser.parse_args()
app=Flask(__name__);app.config.from_object(Config);init_mysql(app)
data=json.loads((Path(__file__).resolve().parents[1]/'data/padron_primaria_2026.json').read_text(encoding='utf-8'))
c=get_conn();q=c.cursor(dictionary=True)
try:
    for r in data['docentes']:
        q.execute('SELECT idpersona FROM padron_importado WHERE clave=%s',(r['clave'],));link=q.fetchone()
        q.execute('SELECT idpersona,nombres,apellidos FROM personas WHERE nombres=%s AND apellidos=%s',(r['nombres'],r['apellidos']))
        matches=[x for x in q.fetchall() if x['nombres']==r['nombres'] and x['apellidos']==r['apellidos']]
        if len(matches)>1 and not link:raise RuntimeError('Coincidencia ambigua: '+r['clave'])
        person=link['idpersona'] if link else matches[0]['idpersona'] if matches else None
        print(r['clave'],r['nombres'],r['apellidos'],'vincular '+str(person) if person else 'crear identidad sin acceso')
        if not args.aplicar:continue
        if not person:
            q.execute('INSERT INTO personas(nombres,apellidos) VALUES (%s,%s)',(r['nombres'],r['apellidos']));person=q.lastrowid
        q.execute('SELECT iddocente FROM docentes WHERE idpersona=%s',(person,))
        if not q.fetchall():q.execute('INSERT INTO docentes(idpersona,tiposervicio) VALUES (%s,%s)',(person,'Educación Física' if r.get('especialidad')=='Educación Física' else 'Docente de aula'))
        q.execute('INSERT IGNORE INTO padron_importado VALUES (%s,%s,%s)',(r['clave'],person,data['fuente']))
        if not r.get('grado') or not r.get('seccion'):continue  # Especialistas sin asignación oficial recibida.
        q.execute('INSERT IGNORE INTO grupos_escolares(anio,grado,seccion) VALUES (%s,%s,%s)',(r['anio'],r['grado'],r['seccion']))
        q.execute('SELECT idgrupo FROM grupos_escolares WHERE anio=%s AND grado=%s AND seccion=%s AND nivel=\'Primaria\'',(r['anio'],r['grado'],r['seccion']));group=q.fetchone()['idgrupo']
        q.execute('INSERT IGNORE INTO asignaciones_docentes VALUES (%s,%s,%s)',(person,group,data['fuente']))
    c.commit() if args.aplicar else c.rollback()
    print('Aplicado sin crear cuentas.' if args.aplicar else 'Resumen solamente. Añada --aplicar para importar.')
finally:q.close();c.close()
