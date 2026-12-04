"""Cada aviso se confirma en la misma transacción que su evento."""
def publish(cur,event_id,row,action):
    if action=='Enviada':
        cur.execute("SELECT DISTINCT idpersona FROM credenciales WHERE rol='direccion' AND estado='activo'")
        recipients=[r['idpersona'] for r in cur.fetchall()]
    elif action in ('Observada','Aprobada'):recipients=[row['idautor']]
    else:return
    for person in recipients:
        cur.execute('INSERT IGNORE INTO notificaciones (idevento,iddestinatario) VALUES (%s,%s)',(event_id,person))
