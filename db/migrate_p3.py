"""Relaciones de Primaria y revisión independiente; migración repetible."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from flask import Flask
from app.config import Config
from app.db_mysql import init_mysql,get_conn
app=Flask(__name__);app.config.from_object(Config);init_mysql(app)
c=get_conn();q=c.cursor(dictionary=True)
try:
    q.execute('''CREATE TABLE IF NOT EXISTS grupos_escolares (
      idgrupo INT AUTO_INCREMENT PRIMARY KEY, anio VARCHAR(10) NOT NULL,
      grado VARCHAR(20) NOT NULL, seccion VARCHAR(5) NOT NULL,
      nivel VARCHAR(20) NOT NULL DEFAULT 'Primaria', UNIQUE(anio,nivel,grado,seccion))''')
    q.execute('''CREATE TABLE IF NOT EXISTS asignaciones_docentes (
      idpersona INT NOT NULL, idgrupo INT NOT NULL, fuente VARCHAR(200) NOT NULL,
      PRIMARY KEY(idpersona,idgrupo), FOREIGN KEY(idpersona) REFERENCES personas(idpersona),
      FOREIGN KEY(idgrupo) REFERENCES grupos_escolares(idgrupo))''')
    q.execute('''CREATE TABLE IF NOT EXISTS padron_importado (
      clave VARCHAR(80) PRIMARY KEY, idpersona INT NOT NULL, fuente VARCHAR(200) NOT NULL,
      FOREIGN KEY(idpersona) REFERENCES personas(idpersona))''')
    for name,definition in {'revision_contenido':'INT NOT NULL DEFAULT 1','idarea':'INT NULL','idgrupo_escolar':'INT NULL'}.items():
        q.execute('SHOW COLUMNS FROM plansesion LIKE %s',(name,))
        if not q.fetchone():
            q.execute(f'ALTER TABLE plansesion ADD COLUMN {name} {definition}')
            if name=='revision_contenido':q.execute('UPDATE plansesion SET revision_contenido=version')
    q.execute('SHOW COLUMNS FROM sesion_eventos LIKE %s',('revision_contenido',))
    if not q.fetchone():
        q.execute('ALTER TABLE sesion_eventos ADD COLUMN revision_contenido INT NOT NULL DEFAULT 1')
        q.execute('UPDATE sesion_eventos SET revision_contenido=version')
    for name,col,target in [('fk_sesion_area','idarea','cursos(idcurso)'),('fk_sesion_grupo_escolar','idgrupo_escolar','grupos_escolares(idgrupo)')]:
        q.execute('SELECT 1 FROM information_schema.TABLE_CONSTRAINTS WHERE CONSTRAINT_SCHEMA=DATABASE() AND TABLE_NAME=\'plansesion\' AND CONSTRAINT_NAME=%s',(name,))
        if not q.fetchone():q.execute(f'ALTER TABLE plansesion ADD CONSTRAINT {name} FOREIGN KEY({col}) REFERENCES {target}')
    areas=['Comunicación','Matemática','Ciencia y Tecnología','Personal Social','Educación Religiosa','Arte y Cultura','Educación Física']
    for area in areas:
        q.execute('SELECT idcurso FROM cursos WHERE nombrecurso=%s',(area,))
        if not q.fetchall():q.execute('INSERT INTO cursos(nombrecurso) VALUES (%s)',(area,))
    # Relaciones históricas solo cuando el texto tiene correspondencia exacta.
    q.execute('''UPDATE plansesion p JOIN cursos c ON c.nombrecurso=JSON_UNQUOTE(JSON_EXTRACT(p.sesionjson,'$.area'))
                 SET p.idarea=c.idcurso WHERE p.idarea IS NULL''')
    c.commit();print('P3: relaciones y revisiones preparadas; historial conservado.')
finally:q.close();c.close()
