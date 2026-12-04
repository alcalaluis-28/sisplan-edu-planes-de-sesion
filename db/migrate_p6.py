"""P6 aditiva: propuestas de IA, límites persistentes y trazabilidad."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from flask import Flask
from app.config import Config
from app.db_mysql import init_mysql,get_conn
app=Flask(__name__);app.config.from_object(Config);init_mysql(app)
conn=get_conn();cur=conn.cursor()
try:
    cur.execute('CREATE TABLE IF NOT EXISTS ia_control (id INT PRIMARY KEY)')
    cur.execute('INSERT IGNORE INTO ia_control (id) VALUES (1)')
    cur.execute('''CREATE TABLE IF NOT EXISTS ia_solicitudes (
      idsolicitud CHAR(36) PRIMARY KEY,idpersona INT NOT NULL,idplan INT NOT NULL,
      clave VARCHAR(80) NOT NULL,huella CHAR(64) NOT NULL,revision_base INT NOT NULL,
      contexto_sha256 CHAR(64) NOT NULL,campos_base JSON NOT NULL,propuestas JSON NULL,
      proveedor VARCHAR(30) NOT NULL,modelo VARCHAR(100) NOT NULL,prompt_version VARCHAR(40) NOT NULL,
      estado VARCHAR(20) NOT NULL,error_codigo VARCHAR(40) NULL,
      dia CHAR(10) NOT NULL,mes CHAR(7) NOT NULL,creado DATETIME NOT NULL,
      aceptaciones JSON NOT NULL,uso JSON NULL,
      UNIQUE KEY uq_ia_actor_clave (idpersona,clave),KEY ix_ia_dia (idpersona,dia),KEY ix_ia_mes (mes),
      FOREIGN KEY (idpersona) REFERENCES personas(idpersona),
      FOREIGN KEY (idplan) REFERENCES plansesion(idplan) ON DELETE CASCADE)''')
    conn.commit();print('P6: solicitudes IA y control de cuota disponibles; sin conexión al proveedor.')
finally:cur.close();conn.close()
