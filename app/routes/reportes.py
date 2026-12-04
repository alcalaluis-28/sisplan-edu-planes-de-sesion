"""Conjunto autorizado común a consulta, totales y descargas."""
from collections import Counter
from datetime import datetime, date
import io
import json
from flask import Blueprint, jsonify, request, send_file
from werkzeug.exceptions import BadRequest
from ..auth import requiere_rol
from ..db_mysql import get_conn
from ..school import AREAS, roster_accounts
from ..time_display import LIMA
from .sesiones import actor, visible
reportes_bp=Blueprint('reportes',__name__)
STATES=('Borrador','Pendiente','Observada','Aprobada')

def page_args():
    try:p=int(request.args.get('pagina',1));size=int(request.args.get('tamano',25))
    except ValueError:raise BadRequest('Paginación inválida.')
    if p<1 or size not in (10,25,50,100):raise BadRequest('Paginación inválida.')
    return p,size

def match_metadata(item, filters):
    return all(not filters[key] or filters[key] == str(item.get(key, ''))
               for key in ('anio', 'area', 'grado', 'seccion', 'estado')) and (
        not filters['docente'] or filters['docente'] == str(item['idautor'])
    )


def within_period(when, filters):
    if filters['sin_fecha'] == 'si' and when or filters['sin_fecha'] == 'no' and not when:
        return False
    if filters['desde'] or filters['hasta']:
        return bool(when and (not filters['desde'] or when >= filters['desde'])
                    and (not filters['hasta'] or when <= filters['hasta']))
    return True


def report_chart(cur, roster, submitted, filters):
    teacher_counts = {person: Counter() for person in roster}
    area_counts = {area: Counter() for area in AREAS}

    def count(person, area, status):
        teacher_counts[person][status] += 1
        area_counts.setdefault(area or 'Sin área', Counter())[status] += 1

    for session in submitted:
        count(session['idautor'], session['area'], session['estado'])

    # Los borradores aportan cantidades por sus datos administrativos. La
    # búsqueda por título o código solo se aplica a documentos entregados.
    if roster and not filters['q'] and filters['estado'] in ('', 'Borrador'):
        ids = ','.join(['%s'] * len(roster))
        cur.execute(f"""SELECT idautor,sesionjson FROM plansesion
            WHERE estado='Borrador' AND sesionjson IS NOT NULL AND idautor IN ({ids})""", tuple(roster))
        for row in cur.fetchall():
            content = json.loads(row['sesionjson'])
            item = {**content, 'idautor': row['idautor'], 'estado': 'Borrador'}
            when = (content.get('fechasesion') or '') if filters['tipo_fecha'] == 'clase' else ''
            if match_metadata(item, filters) and within_period(when, filters):
                count(row['idautor'], content.get('area'), 'Borrador')

    def totals(counts):
        return {status: counts[status] for status in STATES}

    return {
        'docentes': [{'idpersona': person, 'nombre': name, 'estados': totals(teacher_counts[person])}
                     for person, name in roster.items()],
        'areas': [{'nombre': area, 'estados': totals(counts)} for area, counts in area_counts.items()],
    }


def dataset(include_chart=False):
    keys=('anio','area','grado','seccion','estado','docente','q','tipo_fecha','desde','hasta','sin_fecha')
    filters={k:request.args.get(k,'').strip() for k in keys}
    if any(len(v)>200 for v in filters.values()):raise BadRequest('Filtro demasiado largo.')
    filters['tipo_fecha']=filters['tipo_fecha'] or 'clase';filters['sin_fecha']=filters['sin_fecha'] or 'todos'
    if filters['tipo_fecha'] not in ('clase','envio') or filters['sin_fecha'] not in ('todos','si','no'):raise BadRequest('Filtro de fecha inválido.')
    if filters['estado'] and filters['estado'] not in STATES:raise BadRequest('Estado inválido.')
    for k in ('desde','hasta'):
        if filters[k]:
            try:date.fromisoformat(filters[k])
            except ValueError:raise BadRequest('Use fechas AAAA-MM-DD.')
    if filters['desde'] and filters['hasta'] and filters['desde']>filters['hasta']:raise BadRequest('El inicio debe ser anterior al final.')
    is_teacher = actor()['rol'] == 'docente'
    if is_teacher:
        filters['docente'] = ''
    conn=get_conn();cur=conn.cursor(dictionary=True)
    try:
        roster = {}
        if is_teacher:
            cur.execute('SELECT * FROM plansesion WHERE idautor=%s ORDER BY idplan DESC',(actor()['idpersona'],))
        else:
            accounts = roster_accounts(cur)
            if accounts:
                ids = ','.join(['%s'] * len(accounts))
                cur.execute(f'''SELECT idpersona, CONCAT_WS(' ',nombres,apellidos) AS nombre FROM personas
                    WHERE idpersona IN ({ids}) ORDER BY apellidos,nombres''', tuple(accounts))
                roster = {person['idpersona']: person['nombre'].strip() for person in cur.fetchall()}
            cur.execute("SELECT * FROM plansesion WHERE estado<>'Borrador' AND sesionjson IS NOT NULL ORDER BY idplan DESC")
        source=cur.fetchall();rows=[];undated=0
        for raw in source:
            if not is_teacher and raw['idautor'] not in roster:
                continue
            row=visible(cur,raw);c=row['contenido'];teacher=c.get('docente',{})
            item={k:c.get(k,'') for k in ('anio','area','grado','seccion','tema','fechasesion','duracion')}
            item.update(idplan=row['idplan'],idautor=row['idautor'],codigo_sesion=row['codigo_sesion'],revision=row['version_contenido'],estado=row['estado'],docente=(teacher.get('nombres','')+' '+teacher.get('apellidos','')).strip(),fechaenvio=row.get('fechaenvio'))
            if not match_metadata(item, filters):continue
            if filters['q'].casefold() not in (item['codigo_sesion']+' '+item['tema']).casefold():continue
            when=item['fechasesion'] if filters['tipo_fecha']=='clase' else (datetime.fromisoformat(item['fechaenvio'].replace('Z','+00:00')).astimezone(LIMA).date().isoformat() if item['fechaenvio'] else '')
            if not when:undated+=1
            if not within_period(when, filters):continue
            item['fecha_filtro']=when;rows.append(item)
        counts=Counter(r['estado'] for r in rows)
        result = dict(items=rows,total=len(rows),estados={k:counts[k] for k in STATES},filtros=filters,sin_fecha=sum(not r['fecha_filtro'] for r in rows),sin_fecha_antes_periodo=undated,generado=datetime.now(LIMA).isoformat(timespec='seconds'),alcance='Sesiones propias, incluidos borradores' if is_teacher else 'Sesiones del padrón enviadas a Dirección. Se muestra la última entrega.')
        if include_chart and not is_teacher:
            result['grafica'] = report_chart(cur, roster, rows, filters)
        return result
    finally:cur.close();conn.close()

@reportes_bp.get('/')
@requiere_rol('docente','direccion')
def listing():
    p,size=page_args();result=dataset(include_chart=True);result['items']=result['items'][(p-1)*size:p*size]
    return jsonify(**result,pagina=p,tamano=size,paginas=(result['total']+size-1)//size)

@reportes_bp.get('/exportar/<format>')
@requiere_rol('docente','direccion')
def export(format):
    if format not in ('xlsx','pdf'):raise BadRequest('Formato inválido.')
    from ..report_export import excel,pdf
    result=dataset();data=excel(result) if format=='xlsx' else pdf(result)
    return send_file(io.BytesIO(data),as_attachment=True,download_name='SISPLAN_reporte_'+datetime.now(LIMA).strftime('%Y%m%d_%H%M%S')+'.'+format,mimetype='application/pdf' if format=='pdf' else 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')

@reportes_bp.get('/resumen')
@requiere_rol('direccion')
def summary():
    d=dataset();s=d['estados'];return jsonify(total=d['total'],pendientes=s['Pendiente'],observadas=s['Observada'],aprobadas=s['Aprobada'])

@reportes_bp.get('/por_docente')
@requiere_rol('direccion')
def teachers():
    groups={}
    for r in dataset()['items']:
        g=groups.setdefault(r['idautor'],dict(idpersona=r['idautor'],docente=r['docente'],total_sesiones=0,aprobadas=0));g['total_sesiones']+=1;g['aprobadas']+=r['estado']=='Aprobada'
    return jsonify(list(groups.values()))
