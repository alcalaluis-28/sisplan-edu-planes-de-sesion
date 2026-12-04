"""Contrato pedagógico de momentos; solo texto validado, nunca HTML del modelo."""
import re
import unicodedata

TITLES = {
    'inicio': ('Motivación', 'Recojo de saberes previos', 'Conflicto cognitivo',
               'Acuerdos de convivencia', 'Propósito de la sesión', 'Criterios de evaluación'),
    'cierre': ('Metacognición', 'Transferencia del aprendizaje y tarea'),
}
MOMENTS = ('inicio', 'desarrollo', 'cierre')


class ProposedFields(dict):
    """Strings compatibles con el editor y títulos del JSON validado del modelo."""
    def __init__(self, fields, titles):
        super().__init__(fields)
        self.titles = titles


def schema(field):
    if field not in MOMENTS:
        return {'type': 'string'}
    title = {'type': 'string'}
    if field in TITLES: title['enum'] = list(TITLES[field])
    count = len(TITLES[field]) if field in TITLES else None
    body = {'type': 'string'}
    if field == 'cierre':
        body['description'] = 'En Metacognición incluye las preguntas ¿Qué aprendimos?, ¿Cómo aprendimos? y ¿Para qué aprendimos?, con reflexión contextualizada. En Transferencia incluye una tarea breve.'
    return {'type': 'object', 'properties': {'secciones': {
        'type': 'array', 'minItems': count or 2, 'maxItems': count or 8,
        'items': {'type': 'object', 'properties': {'titulo': title, 'texto': body},
                  'required': ['titulo', 'texto'], 'additionalProperties': False}}},
        'required': ['secciones'], 'additionalProperties': False}


def text(value, maximum):
    if (not isinstance(value, str) or not value.strip() or len(value) > maximum
            or re.search(r'<[^>]*>|[\x00-\x08\x0b\x0c\x0e-\x1f]', value)):
        raise ValueError('contenido_subapartado')
    return value.strip()


def complete_reflection(value):
    """Aceptar redacciones equivalentes sin perder las tres preguntas explícitas."""
    normalized = ''.join(c for c in unicodedata.normalize('NFD', value.casefold()) if unicodedata.category(c) != 'Mn')
    normalized = re.sub(r'\s+', ' ', normalized)
    questions = re.findall(r'[^?¿]+\?', normalized)
    learning = r'aprend(?:imos|ieron|iste|i|io|ido)\b'
    patterns = (
        r'\bque\s+(?:(?:hemos|han|he|has)\s+)?' + learning,
        r'\bcomo\b[^?]{0,180}\b(?:aprend\w*|descubr\w*|investig\w*|indag\w*|experiment\w*|resolv\w*|averigu\w*|comprend\w*)\b',
        r'\bpara\s+que\b[^?]{0,180}\b(?:aprend\w*|sirv\w*|serv\w*|util\w*|us\w*|aplic\w*)\b',
    )
    return all(any(re.search(pattern, question) for question in questions) for pattern in patterns)


def flatten(raw, requested):
    if not isinstance(raw, dict) or set(raw) != {'campos'} or not isinstance(raw['campos'], dict) or set(raw['campos']) != set(requested):
        raise ValueError('estructura_subapartados')
    result = dict(raw['campos']); all_titles = {}
    for field in requested:
        if field not in MOMENTS: continue
        value = result[field]
        if not isinstance(value, dict) or set(value) != {'secciones'} or not isinstance(value['secciones'], list):
            raise ValueError('faltan_subapartados')
        sections = value['secciones']
        if not 2 <= len(sections) <= 8: raise ValueError('cantidad_subapartados')
        titles = []; lines = []
        for section in sections:
            if not isinstance(section, dict) or set(section) != {'titulo', 'texto'}:
                raise ValueError('subapartado_invalido')
            title = text(section['titulo'], 160)
            if '\n' in title or title in titles: raise ValueError('titulo_subapartado')
            titles.append(title); lines.extend((title, text(section['texto'], 10000)))
        if field in TITLES and tuple(titles) != TITLES[field]:
            raise ValueError('subapartados_requeridos')
        if field == 'cierre':
            if not complete_reflection(sections[0]['texto']):
                raise ValueError('metacognicion_incompleta')
        result[field] = '\n'.join(lines)
        all_titles[field] = titles
    return {'campos': ProposedFields(result, all_titles)}


def formatted(field, value, titles=None):
    """Formatear solo los títulos del contrato, conservando texto editable y listas."""
    if field not in MOMENTS:
        return [{'type': 'paragraph', 'runs': [{'text': line}]} for line in value.split('\n') if line]
    # Propuestas anteriores pueden no tener metadatos de títulos. Reconocer
    # únicamente los rótulos fijos; no convertir párrafos libres en encabezados.
    known = set(titles if titles is not None else TITLES.get(field, ()))
    blocks = []
    for raw in value.split('\n'):
        line = raw.strip()
        if not line: continue
        if line in known:
            blocks.append({'type': 'heading', 'runs': [{'text': line, 'bold': True}]})
            continue
        item = re.match(r'^(?:[•\-]\s+|(\d+)[.)]\s+)(.+)$', line)
        if item:
            ordered = item[1] is not None
            if blocks and blocks[-1]['type'] == 'list' and blocks[-1]['ordered'] == ordered:
                blocks[-1]['items'].append([{'text': item[2]}])
            else:
                blocks.append({'type': 'list', 'ordered': ordered, 'items': [[{'text': item[2]}]]})
        else:
            blocks.append({'type': 'paragraph', 'runs': [{'text': raw}]})
    return blocks


def retain_images(text_blocks, previous):
    """Mantener orden, ancho, alineación y posición de los adjuntos existentes."""
    result = list(text_blocks)
    for index, block in enumerate(previous):
        if block.get('type') == 'image':
            result.insert(min(index, len(result)), dict(block))
    return result
