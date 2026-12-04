"""Migración repetible: conserva IDs y documentos anteriores, sin borrar volúmenes."""
import sys
import json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from flask import Flask
from bson import ObjectId
from app.config import Config
from app.db_mysql import init_mysql, get_conn
from app.db_mongo import init_mongo, get_mongo
from app.session_schema import legacy
app = Flask(__name__)
app.config.from_object(Config)
init_mysql(app)
init_mongo(app)
conn = get_conn()
cur = conn.cursor(dictionary=True)
try:
    additions = {'idautor': 'INT NULL', 'estado': "VARCHAR(16) NOT NULL DEFAULT 'Borrador'",
                 'version': 'INT NOT NULL DEFAULT 1', 'fechaenvio': 'DATETIME NULL',
                 'sincronizado': 'BOOLEAN NOT NULL DEFAULT FALSE'}
    for name, definition in additions.items():
        cur.execute('SHOW COLUMNS FROM plansesion LIKE %s', (name,))
        if not cur.fetchone():
            cur.execute(f'ALTER TABLE plansesion ADD COLUMN {name} {definition}')
    cur.execute('ALTER TABLE plansesion MODIFY idcontenido INT NULL, MODIFY idadministrativo INT NULL')
    cur.execute('''CREATE TABLE IF NOT EXISTS sesion_eventos (
      idevento INT AUTO_INCREMENT PRIMARY KEY, idplan INT NOT NULL, version INT NOT NULL,
      accion VARCHAR(30) NOT NULL, idactor INT NOT NULL, actor VARCHAR(210) NOT NULL,
      fecha DATETIME NOT NULL, comentario TEXT, contenido JSON,
      FOREIGN KEY(idplan) REFERENCES plansesion(idplan), FOREIGN KEY(idactor) REFERENCES personas(idpersona))''')
    cur.execute('''CREATE TABLE IF NOT EXISTS sesion_operaciones (
      idactor INT NOT NULL, clave VARCHAR(80) NOT NULL, huella CHAR(64) NOT NULL,
      respuesta JSON, PRIMARY KEY(idactor, clave), FOREIGN KEY(idactor) REFERENCES personas(idpersona))''')
    cur.execute('''CREATE TABLE IF NOT EXISTS preferencias_docente (
      idpersona INT PRIMARY KEY, datos JSON NOT NULL, FOREIGN KEY(idpersona) REFERENCES personas(idpersona))''')
    cur.execute('SELECT * FROM plansesion WHERE sesionjson IS NULL AND mongo_id IS NOT NULL')
    for row in cur.fetchall():
        content = get_mongo().planes_sesion.find_one({'_id': ObjectId(row['mongo_id'])}) if ObjectId.is_valid(row['mongo_id']) else None
        if not content or not content.get('docente', {}).get('idpersona'):
            raise RuntimeError(f"Plan {row['idplan']}: falta contenido o autor; no se puede migrar silenciosamente")
        cur.execute('SELECT COUNT(*) AS n FROM revisiones WHERE idplan=%s', (row['idplan'],))
        estado = 'Aprobada' if row['fechavalidacion'] else ('Observada' if cur.fetchone()['n'] else 'Pendiente')
        if row['fechavalidacion']:
            cur.fetchone()  # consumir COUNT también para sesiones aprobadas
        data = legacy(content, row)
        cur.execute('UPDATE plansesion SET sesionjson=%s,idautor=%s,estado=%s,fechaenvio=fechacreacion WHERE idplan=%s',
                    (json.dumps(data, ensure_ascii=False), data['docente']['idpersona'], estado, row['idplan']))
    # Importar observaciones previas una sola vez, con el actor real registrado.
    cur.execute('''SELECT r.*,p.nombres,p.apellidos,a.idpersona FROM revisiones r
                   JOIN administrativos a ON a.idadministrativo=r.idadministrativo
                   JOIN personas p ON p.idpersona=a.idpersona''')
    for rev in cur.fetchall():
        marker=f"Observación histórica #{rev['idrevision']}"
        cur.execute('SELECT 1 FROM sesion_eventos WHERE idplan=%s AND accion=%s AND comentario=%s',
                    (rev['idplan'],'Observada',marker+'\n'+rev['comentario']))
        if not cur.fetchone():
            cur.execute('''INSERT INTO sesion_eventos (idplan,version,accion,idactor,actor,fecha,comentario)
                           VALUES (%s,1,'Observada',%s,%s,%s,%s)''',
                        (rev['idplan'],rev['idpersona'],rev['nombres']+' '+rev['apellidos'],rev['fecharevision'],marker+'\n'+rev['comentario']))
    cur.execute("SELECT CONSTRAINT_NAME FROM information_schema.TABLE_CONSTRAINTS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='plansesion' AND CONSTRAINT_NAME='fk_sesion_autor'")
    if not cur.fetchone():
        cur.execute('ALTER TABLE plansesion ADD CONSTRAINT fk_sesion_autor FOREIGN KEY(idautor) REFERENCES personas(idpersona)')
    conn.commit()
    print('Migración P2 aplicada; datos anteriores conservados.')
finally:
    cur.close()
    conn.close()
