"""Contrato limitado de bloques: nunca se almacena HTML ejecutable."""
from werkzeug.exceptions import BadRequest

RICH_FIELDS = ('inicio','desarrollo','cierre','competencias','capacidades','desempenos','criterios','proposito','evidencia','instrumento','enfoque','acciones','competencia_transversal','desempenos_transversales','preparacion','materiales')

def runs(value):
    if not isinstance(value,list) or len(value)>1000:
        raise BadRequest('Formato de texto inválido.')
    result=[]
    for r in value:
        if not isinstance(r,dict) or not isinstance(r.get('text'),str):
            raise BadRequest('Fragmento de texto inválido.')
        t=r['text']
        if len(t)>20000 or any(ord(c)<32 and c not in '\n\t' for c in t):
            raise BadRequest('Texto demasiado largo o inválido.')
        item={'text':t,'bold':r.get('bold') is True,'italic':r.get('italic') is True}
        if r.get('underline') is True:item['underline']=True
        result.append(item)
    return result

def plain(blocks):
    lines=[]
    for b in blocks:
        if b['type']=='image':continue
        for rs in b.get('items',[b.get('runs',[])]):
            lines.append(''.join(r['text'] for r in rs))
    return '\n'.join(lines)

def normalize_blocks(raw, images=None):
    if not isinstance(raw,dict) or set(raw)-set(RICH_FIELDS):
        raise BadRequest('Campos enriquecidos inválidos.')
    result={}; used=set()
    for key,blocks in raw.items():
        if not isinstance(blocks,list) or len(blocks)>500:
            raise BadRequest('Demasiados bloques de contenido.')
        out=[]
        for b in blocks:
            if not isinstance(b,dict):raise BadRequest('Bloque inválido.')
            kind=b.get('type')
            attrs={}
            if b.get('align','left') not in ('left','center','right','justify'):raise BadRequest('Alineación inválida.')
            if b.get('align','left')!='left':attrs['align']=b['align']
            indent=b.get('indent',0)
            if type(indent) is not int or not 0<=indent<=8:raise BadRequest('Sangría inválida.')
            if indent:attrs['indent']=indent
            if kind in ('paragraph','heading'):
                out.append({'type':kind,'runs':runs(b.get('runs')),**attrs})
            elif kind=='list':
                items=b.get('items')
                if not isinstance(items,list) or len(items)>500:raise BadRequest('Lista inválida.')
                out.append({'type':'list','ordered':b.get('ordered') is True,'items':[runs(i) for i in items],**attrs})
            elif kind=='image' and key in ('inicio','desarrollo','cierre'):
                ident=b.get('id')
                if not isinstance(ident,str) or ident in used:raise BadRequest('Imagen repetida o inválida.')
                if images is not None and not any(i['id']==ident and i['momento']==key for i in images):
                    raise BadRequest('La imagen no pertenece a este momento de la sesión.')
                width=b.get('width',100)
                if type(width) is not int or width not in (25,50,75,100):raise BadRequest('Tamaño de presentación inválido.')
                used.add(ident);image={'type':'image','id':ident,**attrs}
                if width!=100:image['width']=width
                out.append(image)
            else:raise BadRequest('Tipo de bloque no permitido.')
        if len(plain(out))>(20000 if key in ('inicio','desarrollo','cierre') else 8000):raise BadRequest('Contenido demasiado extenso.')
        result[key]=out
    return result

def blocks_for(content,key):
    blocks=content.get('bloques',{}).get(key)
    if blocks is None:
        blocks=[{'type':'paragraph','runs':[{'text':s}]} for s in content.get(key,'').split('\n')]
    else:
        blocks=list(blocks)
    ids={b['id'] for b in blocks if b['type']=='image'}
    blocks += [{'type':'image','id':i['id']} for i in content.get('imagenes',[]) if i['momento']==key and i['id'] not in ids]
    return blocks
