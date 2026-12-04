"""Contrato único del editor y las exportaciones. Texto sin HTML."""
import datetime
import re
from werkzeug.exceptions import BadRequest

FIELDS = {
    'anio': 'Año escolar', 'grado': 'Grado', 'seccion': 'Sección', 'aula': 'Aula',
    'area': 'Área', 'fechasesion': 'Fecha de sesión', 'tema': 'Título / tema',
    'duracion': 'Duración total (minutos)',
    'estandar': 'Estándar de aprendizaje', 'competencias': 'Competencias',
    'capacidades': 'Capacidades', 'desempenos': 'Desempeños',
    'criterios': 'Criterios de evaluación', 'proposito': 'Propósito de la sesión',
    'evidencia': 'Evidencia', 'instrumento': 'Instrumento de evaluación',
    'proyecto': 'PIE / proyecto', 'enfoque': 'Enfoque transversal',
    'acciones': 'Actitudes o acciones observables',
    'competencia_transversal': 'Competencia transversal',
    'desempenos_transversales': 'Desempeños transversales',
    'preparacion': 'Preparación antes de la sesión', 'materiales': 'Recursos y materiales',
    'inicio': 'Inicio', 'desarrollo': 'Desarrollo', 'cierre': 'Cierre',
    'tiempo_inicio': 'Tiempo de inicio', 'tiempo_desarrollo': 'Tiempo de desarrollo',
    'tiempo_cierre': 'Tiempo de cierre', 'recursos_inicio': 'Recursos de inicio',
    'recursos_desarrollo': 'Recursos de desarrollo', 'recursos_cierre': 'Recursos de cierre',
}
REQUIRED = ('area', 'tema', 'competencias', 'capacidades', 'desempenos', 'criterios', 'proposito',
            'evidencia', 'instrumento', 'enfoque', 'acciones', 'competencia_transversal',
            'desempenos_transversales', 'preparacion', 'materiales', 'inicio', 'desarrollo', 'cierre')
MOMENTS = ('inicio', 'desarrollo', 'cierre')


def normalize(raw):
    if not isinstance(raw, dict):
        raise BadRequest('El contenido debe ser un objeto JSON.')
    data = {}
    for key, label in FIELDS.items():
        value = raw.get(key, '')
        limit = 20000 if key in MOMENTS else 8000
        if key in ('anio', 'grado', 'seccion', 'aula', 'area', 'tema', 'fechasesion','duracion') or key.startswith('tiempo_'):
            limit = 200
        if not isinstance(value, str) or len(value) > limit or re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', value):
            raise BadRequest(f'{label}: texto inválido o superior a {limit} caracteres.')
        data[key] = value.strip()
    if data['fechasesion']:
        try:
            datetime.date.fromisoformat(data['fechasesion'])
        except ValueError:
            raise BadRequest('Fecha de sesión inválida.')
    version=raw.get('version_formulario',1)
    if type(version) is not int or version not in (1,2):raise BadRequest('Versión del formulario inválida.')
    data['version_formulario']=version
    if data['duracion'] and (not data['duracion'].isdigit() or not 1<=int(data['duracion'])<=1440):
        raise BadRequest('La duración total debe ser un número de minutos entre 1 y 1440.')
    from .rich_content import normalize_blocks, plain
    if 'bloques' in raw:
        if raw.get('formato_bloques',1) not in (1,2):raise BadRequest('Versión de formato no admitida.')
        data['formato_bloques']=2
        data['bloques'] = normalize_blocks(raw['bloques'])
        for key, blocks in data['bloques'].items():
            data[key] = plain(blocks).strip()
    return data


def missing(data):
    absent=[FIELDS[k] for k in REQUIRED if not data.get(k, '').strip()]
    if data.get('version_formulario')==2 and not data.get('duracion'):absent.append(FIELDS['duracion'])
    return absent


def validate_duration(data):
    if data.get('version_formulario')!=2:return
    times=[data.get('tiempo_'+m,'') for m in MOMENTS]
    if any(t and (not re.fullmatch(r'\d+(?:\s*min(?:utos)?)?',t) or not 1<=int(re.match(r'\d+',t).group())<=1440) for t in times):
        raise BadRequest('Los tiempos de cada momento deben expresarse en minutos positivos.')
    if all(times) and data.get('duracion') and sum(int(re.match(r'\d+',t).group()) for t in times)!=int(data['duracion']):
        raise BadRequest('La suma de Inicio, Desarrollo y Cierre debe coincidir con la duración total.')


def legacy(content, row):
    data = {}
    for key in FIELDS:
        value = content.get(key, content.get('momentos', {}).get(key, ''))
        data[key] = '\n'.join(str(x) for x in value) if isinstance(value, list) else str(value or '')
    data['anio'] = data['anio'] or '2026'
    data['fechasesion'] = row['fechasesion'].date().isoformat() if row.get('fechasesion') else ''
    data['docente'] = content.get('docente', {})
    data['imagenes'] = []
    if content.get('imagen'):
        from .uploads import nombre_imagen
        name = nombre_imagen(content['imagen'])
        if name:
            data['imagenes'].append({'id': name, 'momento': 'desarrollo', 'descripcion': ''})
    data['curriculo'] = None
    return data
