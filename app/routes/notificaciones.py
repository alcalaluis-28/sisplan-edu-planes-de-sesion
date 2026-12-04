"""Lectura y marcado privado de avisos internos; paginación por identificador."""
from flask import Blueprint,jsonify,request
from werkzeug.exceptions import NotFound,BadRequest
from ..auth import requiere_rol
from ..db_mysql import get_conn
from ..time_display import utc_iso
notificaciones_bp=Blueprint('notificaciones',__name__)


def scope():
    person=request.usuario_actual
    role="p.idautor=%s" if person['rol']=='docente' else "p.estado<>'Borrador'"
    return 'n.iddestinatario=%s AND '+role, (person['idpersona'],person['idpersona']) if person['rol']=='docente' else (person['idpersona'],)


@notificaciones_bp.get('/')
@requiere_rol('docente','direccion')
def listing():
    clause,args=scope();conn=get_conn();cur=conn.cursor(dictionary=True)
    try:
        try:before=int(request.args.get('antes','0'))
        except ValueError:raise BadRequest('Página de notificaciones inválida.')
        joins=' FROM notificaciones n JOIN sesion_eventos e ON e.idevento=n.idevento JOIN plansesion p ON p.idplan=e.idplan '
        cur.execute('SELECT COUNT(*) AS n'+joins+'WHERE '+clause+' AND n.leida_en IS NULL',args);unread=cur.fetchone()['n']
        paging=' AND n.idnotificacion<%s' if before else ''
        cur.execute('''SELECT n.idnotificacion,n.leida_en,e.idplan,e.accion,e.actor,e.fecha,e.comentario,e.revision_contenido,p.codigo_sesion,
          JSON_UNQUOTE(JSON_EXTRACT(e.contenido,'$.tema')) AS tema'''+joins+'WHERE '+clause+paging+' ORDER BY n.idnotificacion DESC LIMIT 31',args+((before,) if before else ()))
        rows=cur.fetchall();more=len(rows)>30;rows=rows[:30]
        for r in rows:
            r['fecha']=utc_iso(r['fecha']);r['leida_en']=utc_iso(r['leida_en']) if r['leida_en'] else None
            r['url']=f"/{request.usuario_actual['rol']}/sesion/{r['idplan']}"
        return jsonify({'items':rows,'no_leidas':unread,'siguiente':rows[-1]['idnotificacion'] if more else None})
    finally:cur.close();conn.close()


@notificaciones_bp.put('/<int:id>/leida')
@requiere_rol('docente','direccion')
def read(id):
    clause,args=scope();conn=get_conn();cur=conn.cursor(dictionary=True)
    try:
        cur.execute('''SELECT n.idnotificacion FROM notificaciones n JOIN sesion_eventos e ON e.idevento=n.idevento
        JOIN plansesion p ON p.idplan=e.idplan WHERE n.idnotificacion=%s AND '''+clause,(id,)+args)
        if not cur.fetchone():raise NotFound('Notificación no disponible.')
        cur.execute('UPDATE notificaciones SET leida_en=COALESCE(leida_en,UTC_TIMESTAMP()) WHERE idnotificacion=%s',(id,))
        conn.commit();return jsonify({'leida':True})
    finally:cur.close();conn.close()
