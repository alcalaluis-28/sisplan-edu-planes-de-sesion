"""P7 aditiva: PDF enviado estable y comentarios por revisión/página."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from flask import Flask
from app.config import Config
from app.db_mysql import init_mysql,get_conn
app=Flask(__name__);app.config.from_object(Config);init_mysql(app)
c=get_conn();q=c.cursor()
try:
 q.execute('''CREATE TABLE IF NOT EXISTS revision_documentos (
 idplan INT NOT NULL, revision INT NOT NULL, pdf LONGBLOB NOT NULL, paginas INT NOT NULL,
 creado DATETIME NOT NULL, PRIMARY KEY(idplan,revision),
 FOREIGN KEY(idplan) REFERENCES plansesion(idplan) ON DELETE CASCADE)''')
 q.execute('''CREATE TABLE IF NOT EXISTS revision_comentarios (
 id CHAR(36) PRIMARY KEY,idplan INT NOT NULL,revision INT NOT NULL,idactor INT NOT NULL,
 pagina INT NOT NULL,x DOUBLE NOT NULL,y DOUBLE NOT NULL,texto TEXT NOT NULL,
 version INT NOT NULL DEFAULT 1,publicado BOOLEAN NOT NULL DEFAULT FALSE,
 creado DATETIME NOT NULL,editado DATETIME NOT NULL,
 FOREIGN KEY(idplan,revision) REFERENCES revision_documentos(idplan,revision) ON DELETE CASCADE,
 FOREIGN KEY(idactor) REFERENCES personas(idpersona), KEY ix_revision(idplan,revision))''')
 c.commit();print('P7: documentos de revisión y comentarios disponibles.')
finally:q.close();c.close()
