import mysql.connector
import time
from mysql.connector import pooling

_pool = None


def init_mysql(app):
    global _pool
    for intento in range(12):
        try:
            _pool = _crear_pool(app)
            return
        except mysql.connector.Error:
            if intento == 11:
                raise
            app.logger.warning("MySQL no disponible. Reintento %s de 12", intento + 1)
            time.sleep(2)


def _crear_pool(app):
    return pooling.MySQLConnectionPool(
        pool_name="sisplan_pool",
        pool_size=5,
        host=app.config["MYSQL_HOST"],
        port=app.config["MYSQL_PORT"],
        user=app.config["MYSQL_USER"],
        password=app.config["MYSQL_PASSWORD"],
        database=app.config["MYSQL_DATABASE"],
        charset="utf8mb4",
        collation="utf8mb4_unicode_ci",
        connection_timeout=5,
        time_zone="+00:00",
    )


def get_conn():
    return _pool.get_connection()
