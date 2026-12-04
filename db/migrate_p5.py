"""P5 aditiva y repetible: identidad, confirmaciones y avisos de eventos reales."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from flask import Flask
from app.config import Config
from app.db_mysql import init_mysql,get_conn
app=Flask(__name__);app.config.from_object(Config);init_mysql(app)
conn=get_conn();cur=conn.cursor()
try:
    cur.execute("SHOW COLUMNS FROM plansesion LIKE 'codigo_sesion'")
    if not cur.fetchone():
        cur.execute('ALTER TABLE plansesion ADD COLUMN codigo_sesion VARCHAR(40) NULL, ADD UNIQUE KEY uq_codigo_sesion (codigo_sesion)')
    # Usa fecha de creación; no cambia contenidos, revisiones ni aprobaciones anteriores.
    cur.execute("UPDATE plansesion SET codigo_sesion=CONCAT('SIS-',YEAR(fechacreacion),'-',LPAD(idplan,GREATEST(6,LENGTH(idplan)),'0')) WHERE codigo_sesion IS NULL")
    cur.execute('''CREATE TABLE IF NOT EXISTS sesion_confirmaciones (
      idconfirmacion INT AUTO_INCREMENT PRIMARY KEY, idevento INT NOT NULL UNIQUE,
      idpersona INT NOT NULL, revision_contenido INT NOT NULL,
      contenido_sha256 CHAR(64) NOT NULL, plantilla VARCHAR(60) NOT NULL,
      pdf_sha256 CHAR(64) NOT NULL, docx_sha256 CHAR(64) NOT NULL, fecha DATETIME NOT NULL,
      FOREIGN KEY (idevento) REFERENCES sesion_eventos(idevento) ON DELETE CASCADE,
      FOREIGN KEY (idpersona) REFERENCES personas(idpersona))''')
    cur.execute('''CREATE TABLE IF NOT EXISTS notificaciones (
      idnotificacion INT AUTO_INCREMENT PRIMARY KEY, idevento INT NOT NULL,
      iddestinatario INT NOT NULL, leida_en DATETIME NULL,
      UNIQUE KEY uq_aviso_evento_destinatario (idevento,iddestinatario),
      KEY ix_aviso_destinatario (iddestinatario,leida_en,idnotificacion),
      FOREIGN KEY (idevento) REFERENCES sesion_eventos(idevento) ON DELETE CASCADE,
      FOREIGN KEY (iddestinatario) REFERENCES personas(idpersona))''')
    # Sin crear eventos ficticios: los avisos iniciales apuntan al historial existente.
    cur.execute('''INSERT IGNORE INTO notificaciones (idevento,iddestinatario)
      SELECT e.idevento,c.idpersona FROM sesion_eventos e JOIN credenciales c
      ON c.rol='direccion' AND c.estado='activo' WHERE e.accion='Enviada' ''')
    cur.execute('''INSERT IGNORE INTO notificaciones (idevento,iddestinatario)
      SELECT e.idevento,p.idautor FROM sesion_eventos e JOIN plansesion p ON p.idplan=e.idplan
      WHERE e.accion IN ('Observada','Aprobada') AND p.idautor IS NOT NULL''')
    conn.commit();print('P5: códigos, confirmaciones y notificaciones disponibles; contenido anterior conservado.')
finally:cur.close();conn.close()
