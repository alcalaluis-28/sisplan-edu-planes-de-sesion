from flask import Flask, jsonify, request
from werkzeug.exceptions import HTTPException
from mysql.connector import Error as MySQLError
from pymongo.errors import PyMongoError
from .config import Config
from .db_mysql import init_mysql, get_conn
from .db_mongo import init_mongo, get_mongo


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    if not app.config["SECRET_KEY"] or len(app.config["SECRET_KEY"]) < 32:
        raise RuntimeError("Configure SECRET_KEY con al menos 32 caracteres en el entorno.")
    init_mysql(app)
    init_mongo(app)

    @app.before_request
    def bloquear_adjuntos_publicos():
        # Ningún archivo histórico debe volver a exponerse por /static.
        if request.path.startswith("/static/uploads/"):
            return jsonify({"error": "Archivo no disponible"}), 404

    @app.after_request
    def cabeceras_seguras(respuesta):
        respuesta.headers["X-Content-Type-Options"] = "nosniff"
        respuesta.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        if request.path.startswith("/api/"):
            respuesta.headers["Cache-Control"] = "private, no-store"
        return respuesta

    @app.errorhandler(413)
    def archivo_demasiado_grande(_error):
        return jsonify({"error": "La solicitud supera el tamaño máximo permitido de 3 MB."}), 413

    @app.errorhandler(MySQLError)
    @app.errorhandler(PyMongoError)
    def fallo_base_datos(error):
        app.logger.exception("Base de datos no disponible")
        return jsonify({"error": "Servicio de datos temporalmente no disponible."}), 503

    @app.errorhandler(Exception)
    def fallo_inesperado(error):
        if isinstance(error, HTTPException):
            if error.code in (404, 405) and not request.path.startswith("/api/"):
                return error
            return jsonify({"error": error.description}), error.code
        app.logger.exception("Error no controlado")
        return jsonify({"error": "Error interno. Intente nuevamente."}), 500

    @app.route("/api/health")
    def health():
        conn = None
        cur = None
        try:
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("SELECT 1")
            cur.fetchone()
            get_mongo().command("ping")
        except Exception:
            app.logger.warning("Comprobación de disponibilidad de bases de datos fallida")
            return jsonify({"status": "ERROR", "mensaje": "Una base de datos no está disponible"}), 503
        finally:
            if cur is not None:
                cur.close()
            if conn is not None:
                conn.close()
        return jsonify({"status": "OK", "mysql": "OK", "mongodb": "OK"})

    from .routes.views import views_bp
    app.register_blueprint(views_bp)

    from .auth import auth_bp
    app.register_blueprint(auth_bp, url_prefix="/api/auth")

    from .routes.sesiones import sesiones_bp
    app.register_blueprint(sesiones_bp, url_prefix="/api/sesiones")

    from .routes.revision import revision_bp
    app.register_blueprint(revision_bp, url_prefix='/api/sesiones')

    from .routes.reportes import reportes_bp
    app.register_blueprint(reportes_bp, url_prefix="/api/reportes")
    from .routes.usuarios import usuarios_bp
    app.register_blueprint(usuarios_bp, url_prefix="/api/usuarios")
    from .routes.asistencia import asistencia_bp
    app.register_blueprint(asistencia_bp, url_prefix="/api/asistencia")
    from .routes.curriculo import curriculo_bp
    app.register_blueprint(curriculo_bp, url_prefix="/api/curriculo")
    from .routes.panel import panel_bp
    app.register_blueprint(panel_bp, url_prefix="/api/panel")

    from .routes.notificaciones import notificaciones_bp
    app.register_blueprint(notificaciones_bp, url_prefix="/api/notificaciones")

    # Un trabajador ligero reintenta la copia cada 30 segundos. La marca SQL
    # pendiente sobrevive a reinicios; los bloqueos evitan réplicas fuera de orden.
    if not app.config.get("TESTING"):
        import threading
        from .session_store import reconcile
        def sincronizar():
            while not stop.wait(30):
                with app.app_context():
                    try:
                        reconcile()
                    except Exception:
                        app.logger.warning("Copia Mongo pendiente; se reintentará automáticamente.")
        stop = threading.Event()
        threading.Thread(target=sincronizar, daemon=True, name="replica-sesiones").start()
    return app
