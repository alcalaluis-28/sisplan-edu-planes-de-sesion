"""Catálogo versionado y selección verificable con copia de textos por sesión."""
import copy
import json
from functools import lru_cache
from pathlib import Path
from werkzeug.exceptions import BadRequest

DATA = Path(__file__).resolve().parents[1]/'data'
CATALOGUE = DATA/'curriculo_primaria_v2.json'
LEGACY = DATA/'curriculo_provisional.json'


@lru_cache(maxsize=4)
def _read(path,mtime):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def catalogue():
    return _read(str(CATALOGUE),CATALOGUE.stat().st_mtime_ns)


def find(identifier):
    for path in (CATALOGUE,LEGACY):
        if not path.exists(): continue
        cat = _read(str(path),path.stat().st_mtime_ns)
        item = next((i for i in cat['items'] if i['id']==identifier),None)
        if item:return cat,item
    raise BadRequest('La competencia seleccionada no existe en el catálogo.')


def snapshot(selections,content):
    if not isinstance(selections,list) or len(selections)>8:
        raise BadRequest('Selección curricular inválida; máximo ocho competencias.')
    if not selections:return None
    chosen=[]; seen=set()
    for selection in selections:
        if not isinstance(selection,dict) or not isinstance(selection.get('id'),str):
            raise BadRequest('Referencia curricular inválida.')
        cat,item=find(selection['id'])
        if item['id'] in seen:raise BadRequest('Competencia repetida.')
        seen.add(item['id'])
        if str(item['grado'])!=content.get('grado') or (not item.get('transversal') and item['area']!=content.get('area')):
            raise BadRequest('La selección curricular no corresponde al área y grado de la sesión.')
        result={k:copy.deepcopy(item[k]) for k in ('id','competencia_id','area','grado','competencia','estado','fuente_url') if k in item}
        result.update(version=cat['version'],transversal=item.get('transversal',False),pagina_pdf=item.get('pagina_pdf'),
                      procedencia=item['procedencia'])
        for key in ('capacidades','desempenos'):
            requested=selection.get(key,[])
            if not isinstance(requested,list) or not all(isinstance(x,str) for x in requested) or len(requested)!=len(set(requested)):
                raise BadRequest('Selección de '+key+' inválida.')
            records={x['id']:x for x in item.get(key+'_detalle',[])}
            if any(x not in records for x in requested):raise BadRequest('La referencia de '+key+' no pertenece a la competencia.')
            result[key]=[copy.deepcopy(records[x]) for x in requested]
        chosen.append(result)
    # original permite seguir interpretando las sesiones del contrato anterior.
    main=next((i for i in chosen if not i['transversal']),chosen[0])
    return {'version':catalogue()['version'],'estado':'provisional','procedencia':main['procedencia'],
            'selecciones':chosen,'original':{'area':main['area'],'grado':main['grado']}}


def validate_snapshot(content):
    curr=content.get('curriculo')
    if not curr:return
    if curr.get('selecciones'):
        if any(str(i['grado'])!=content.get('grado') or (not i.get('transversal') and i['area']!=content.get('area')) for i in curr['selecciones']):
            raise BadRequest('Desvincule la selección curricular antes de cambiar área o grado y conserve sus textos para revisión.')
    else:
        old=curr['original']
        if old['area']!=content.get('area') or str(old['grado'])!=content.get('grado'):
            raise BadRequest('La sugerencia no corresponde al área y grado. Desvincule la sugerencia para conservar y revisar sus textos.')
