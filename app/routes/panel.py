"""Indicadores de lectura, siempre acotados al rol y año escolar seleccionado."""
import json
import re
from collections import Counter
from flask import Blueprint,jsonify,request
from werkzeug.exceptions import BadRequest
from ..auth import requiere_rol
from ..db_mysql import get_conn
from ..time_display import utc_iso
from .sesiones import visible

panel_bp=Blueprint('panel',__name__)


@panel_bp.get('/')
@requiere_rol('docente','direccion')
def dashboard():
    year=request.args.get('anio','2026')
    if not re.fullmatch(r'\d{4}',year):raise BadRequest('Año escolar inválido.')
    person=request.usuario_actual
    conn=get_conn();cur=conn.cursor(dictionary=True)
    try:
        if person['rol']=='docente':
            cur.execute('SELECT * FROM plansesion WHERE idautor=%s AND sesionjson IS NOT NULL ORDER BY idplan DESC',(person['idpersona'],))
        else:
            cur.execute("SELECT * FROM plansesion WHERE estado<>'Borrador' AND sesionjson IS NOT NULL ORDER BY idplan DESC")
        rows=cur.fetchall();summaries=[];years={'2026'};history=[]
        for raw in rows:
            row=visible(cur,raw);content=row['contenido']
            school_year=content.get('anio') or (content.get('fechasesion') or row.get('fechacreacion') or '')[:4]
            if re.fullmatch(r'\d{4}',school_year):years.add(school_year)
            if school_year!=year:continue
            teacher=content.get('docente',{})
            item={k:row[k] for k in ('idplan','estado','version','codigo_sesion','version_contenido')}
            item.update({k:content.get(k,'') for k in ('tema','area','grado','seccion','fechasesion')})
            item['docente']=' '.join(filter(None,(teacher.get('nombres'),teacher.get('apellidos'))))
            summaries.append(item)
            for event in row['historial']:
                if person['rol']=='direccion' and event['accion'] not in ('Enviada','Observada','Aprobada'):continue
                history.append({k:event[k] for k in ('accion','actor','fecha','comentario')}|{'idplan':row['idplan'],'tema':item['tema']})
        states=('Borrador','Pendiente','Observada','Aprobada') if person['rol']=='docente' else ('Pendiente','Observada','Aprobada')
        counts=Counter(i['estado'] for i in summaries)
        by_teacher=Counter(i['docente'] for i in summaries)
        return jsonify({'anio':year,'anios':sorted(years,reverse=True),'total':len(summaries),
                        'estados':{s:counts[s] for s in states},'recientes':summaries[:5],
                        'actividad':sorted(history,key=lambda e:e['fecha'],reverse=True)[:8],
                        'avisos':[i for i in summaries if i['estado']==('Observada' if person['rol']=='docente' else 'Pendiente')][:5],
                        'por_docente':[{'docente':name,'cantidad':count} for name,count in by_teacher.most_common(5)] if person['rol']=='direccion' else []})
    finally:cur.close();conn.close()
