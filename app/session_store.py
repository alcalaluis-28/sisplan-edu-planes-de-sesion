"""Persistencia transaccional y réplica recuperable; MySQL es la fuente de verdad."""
import json
from bson import ObjectId
from .db_mysql import get_conn
from .db_mongo import get_mongo


def decode(row):
    if row:
        row['contenido'] = json.loads(row.pop('sesionjson'))
    return row


def reconcile(limit=20):
    # Bloquear cada fila impide publicar una versión vieja después de una nueva.
    conn = get_conn()
    cur = conn.cursor(dictionary=True)
    count = 0
    try:
        cur.execute('SELECT idplan FROM plansesion WHERE sincronizado=0 AND sesionjson IS NOT NULL ORDER BY idplan LIMIT %s', (limit,))
        ids = [r['idplan'] for r in cur.fetchall()]
        conn.commit()
        for idplan in ids:
            cur.execute('SELECT * FROM plansesion WHERE idplan=%s FOR UPDATE', (idplan,))
            row = cur.fetchone()
            if row and not row['sincronizado']:
                content = json.loads(row['sesionjson'])
                content.update({'_id': ObjectId(row['mongo_id']), 'idplan': idplan,
                                'version': row['version'], 'estado': row['estado']})
                get_mongo().planes_sesion.replace_one({'_id': content['_id']}, content, upsert=True)
                cur.execute('UPDATE plansesion SET sincronizado=1 WHERE idplan=%s', (idplan,))
                count += 1
            conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
    return count
