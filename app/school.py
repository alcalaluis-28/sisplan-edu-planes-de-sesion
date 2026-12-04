"""Catálogo de áreas por sesión y asignaciones anuales verificadas."""
import json
from pathlib import Path

from werkzeug.exceptions import BadRequest
AREAS=('Comunicación','Matemática','Ciencia y Tecnología','Personal Social','Educación Religiosa','Arte y Cultura','Educación Física')

PADRON = Path(__file__).resolve().parents[1] / 'data/padron_primaria_2026.json'


def roster_accounts(cur):
    if not PADRON.is_file():
        return {}
    roster = {entry['clave']: entry['usuario'] for entry in json.loads(PADRON.read_text(encoding='utf-8'))['docentes']}
    cur.execute('SELECT clave,idpersona FROM padron_importado')
    return {row['idpersona']: roster[row['clave']] for row in cur.fetchall() if row['clave'] in roster}


def assignments(cur,person):
    cur.execute('''SELECT g.* FROM grupos_escolares g JOIN asignaciones_docentes a USING(idgrupo)
                   WHERE a.idpersona=%s ORDER BY anio DESC,grado,seccion''',(person,))
    return cur.fetchall()

def relations(cur,person,content):
    area=content.get('area',''); area_id=None;group_id=None
    if area in AREAS:
        cur.execute('SELECT idcurso FROM cursos WHERE nombrecurso=%s ORDER BY idcurso LIMIT 1',(area,));r=cur.fetchone()
        area_id=r['idcurso'] if r else None
    groups=assignments(cur,person)
    year_groups=[g for g in groups if g['anio']==content.get('anio')]
    if year_groups:
        group=next((g for g in year_groups if g['grado']==content.get('grado') and g['seccion']==content.get('seccion')),None)
        if not group:raise BadRequest('El grado y sección deben corresponder a su asignación del año elegido.')
        group_id=group['idgrupo']
    return area_id,group_id

def validate_curriculum(content):
    from .curriculum import validate_snapshot
    validate_snapshot(content)
