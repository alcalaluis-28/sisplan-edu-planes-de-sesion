"""Autenticación y control de acceso con estado de cuenta vigente."""
import datetime as dt
import hashlib
from functools import wraps

import jwt
from flask import Blueprint, current_app, jsonify, request
from werkzeug.security import check_password_hash, generate_password_hash

from .db_mysql import get_conn

auth_bp = Blueprint("auth", __name__)
MAX_INTENTOS = 8
DEMO_USERS = ('docente.prueba', 'docente.prueba2', 'direccion.prueba', 'docente.demo', 'direccion.demo')
DIRECTOR_USERNAME = 'direccion.director'
PASSWORD_ERROR = 'La nueva clave debe tener entre 8 y 24 caracteres.'


def _cuenta_habilitada(cuenta):
    usuario = cuenta["usuario"].casefold()
    return (
        cuenta["estado"] == "activo"
        and usuario not in DEMO_USERS
        and (cuenta["rol"] != "direccion" or usuario == DIRECTOR_USERNAME)
    )


def valid_password(value):
    return isinstance(value, str) and 8 <= len(value) <= 24 and bool(value.strip())

VENTANA = dt.timedelta(minutes=15)


def _clave_intento(usuario):
    return hashlib.sha256(usuario.casefold().encode("utf-8")).hexdigest()


def _bloqueado(usuario):
    conn = get_conn()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute("SELECT bloqueado_hasta FROM intentos_login WHERE clave = %s", (_clave_intento(usuario),))
        fila = cur.fetchone()
        return bool(fila and fila["bloqueado_hasta"] and fila["bloqueado_hasta"] > dt.datetime.utcnow())
    finally:
        cur.close()
        conn.close()


def _registrar_fallo(usuario):
    clave = _clave_intento(usuario)
    ahora = dt.datetime.utcnow()
    conn = get_conn()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute("INSERT IGNORE INTO intentos_login (clave, intentos, ventana_inicio) VALUES (%s, 0, %s)",
                    (clave, ahora))
        cur.execute("SELECT intentos, ventana_inicio FROM intentos_login WHERE clave = %s FOR UPDATE", (clave,))
        fila = cur.fetchone()
        vigente = ahora - fila["ventana_inicio"] < VENTANA
        intentos = fila["intentos"] + 1 if vigente else 1
        inicio = fila["ventana_inicio"] if vigente else ahora
        bloqueo = ahora + VENTANA if intentos >= MAX_INTENTOS else None
        cur.execute("UPDATE intentos_login SET intentos = %s, ventana_inicio = %s, bloqueado_hasta = %s WHERE clave = %s",
                    (intentos, inicio, bloqueo, clave))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def _limpiar_fallos(usuario):
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("DELETE FROM intentos_login WHERE clave = %s", (_clave_intento(usuario),))
        conn.commit()
    finally:
        cur.close()
        conn.close()


@auth_bp.route("/login", methods=["POST"])
def login():
    datos = request.get_json(silent=True)
    if not isinstance(datos, dict):
        return jsonify({"error": "Envíe usuario y clave en JSON"}), 400
    usuario = datos.get("usuario")
    clave = datos.get("clave")
    if not isinstance(usuario, str) or not isinstance(clave, str) or not usuario.strip() or not clave:
        return jsonify({"error": "Debe enviar usuario y clave"}), 400
    usuario = usuario.strip()
    if len(usuario) > 50 or len(clave) > 512:
        return jsonify({"error": "Credenciales inválidas"}), 400
    if usuario.casefold() in DEMO_USERS:
        return jsonify({"error": "Usuario o clave incorrectos"}), 401
    if _bloqueado(usuario):
        return jsonify({"error": "Demasiados intentos. Espere 15 minutos."}), 429

    conn = get_conn()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute(
            """SELECT c.idcredencial, c.idpersona, c.usuario, c.clave_hash, c.rol,
                      c.estado, c.auth_version, c.requiere_cambio, p.nombres, p.apellidos
               FROM credenciales c JOIN personas p ON p.idpersona = c.idpersona
               WHERE c.usuario = %s""", (usuario,))
        fila = cur.fetchone()
    finally:
        cur.close()
        conn.close()

    if not fila or not _cuenta_habilitada(fila) or not check_password_hash(fila["clave_hash"], clave):
        _registrar_fallo(usuario)
        return jsonify({"error": "Usuario o clave incorrectos"}), 401

    _limpiar_fallos(usuario)
    payload = {
        "idcredencial": fila["idcredencial"],
        "auth_version": fila["auth_version"],
        "exp": dt.datetime.utcnow() + dt.timedelta(hours=8),
    }
    token = jwt.encode(payload, current_app.config["SECRET_KEY"], algorithm="HS256")
    return jsonify({
        "token": token,
        "rol": fila["rol"],
        "nombres": fila["nombres"],
        "apellidos": fila["apellidos"],
        "requiere_cambio": bool(fila["requiere_cambio"]),
    })


def requiere_rol(*roles_permitidos):
    def decorador(funcion):
        @wraps(funcion)
        def envoltura(*args, **kwargs):
            encabezado = request.headers.get("Authorization", "")
            if not encabezado.startswith("Bearer "):
                return jsonify({"error": "Token no proporcionado"}), 401
            try:
                payload = jwt.decode(encabezado.split(" ", 1)[1], current_app.config["SECRET_KEY"],
                                     algorithms=["HS256"])
            except jwt.ExpiredSignatureError:
                return jsonify({"error": "La sesión ha expirado"}), 401
            except jwt.InvalidTokenError:
                return jsonify({"error": "Token inválido"}), 401
            idcredencial = payload.get("idcredencial")
            version = payload.get("auth_version")
            if not isinstance(idcredencial, int) or not isinstance(version, int):
                return jsonify({"error": "Token inválido"}), 401
            conn = get_conn()
            cur = conn.cursor(dictionary=True)
            try:
                cur.execute(
                    """SELECT c.idcredencial, c.idpersona, c.usuario, c.rol, c.estado,
                              c.auth_version, c.requiere_cambio, p.nombres, p.apellidos
                       FROM credenciales c JOIN personas p ON p.idpersona = c.idpersona
                       WHERE c.idcredencial = %s""", (idcredencial,))
                actual = cur.fetchone()
            finally:
                cur.close()
                conn.close()
            if not actual or not _cuenta_habilitada(actual) or actual["auth_version"] != version:
                return jsonify({"error": "La sesión ha expirado"}), 401
            if actual["rol"] not in roles_permitidos:
                return jsonify({"error": "No tiene permisos para esta acción"}), 403
            if actual["requiere_cambio"] and request.endpoint != "auth.cambiar_clave":
                return jsonify({"error": "Cambie la contraseña temporal antes de usar el sistema.","requiere_cambio": True}), 403
            request.usuario_actual = actual
            return funcion(*args, **kwargs)
        return envoltura
    return decorador


@auth_bp.route("/cambiar-clave", methods=["POST"])
@requiere_rol("docente", "direccion")
def cambiar_clave():
    datos = request.get_json(silent=True)
    if not isinstance(datos, dict):
        return jsonify({"error": "Envíe las claves en JSON"}), 400
    anterior = datos.get("clave_actual")
    nueva = datos.get("clave_nueva")
    if not isinstance(anterior, str) or len(anterior) > 512 or not valid_password(nueva):
        return jsonify({"error": PASSWORD_ERROR}), 400
    conn = get_conn()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute("SELECT clave_hash FROM credenciales WHERE idcredencial = %s FOR UPDATE",
                    (request.usuario_actual["idcredencial"],))
        fila = cur.fetchone()
        if not fila or not check_password_hash(fila["clave_hash"], anterior):
            conn.rollback()
            return jsonify({"error": "Clave actual incorrecta"}), 400
        if check_password_hash(fila["clave_hash"], nueva):
            conn.rollback()
            return jsonify({"error": "La nueva clave debe ser diferente"}), 400
        cur.execute("UPDATE credenciales SET clave_hash = %s, requiere_cambio = FALSE, auth_version = auth_version + 1 WHERE idcredencial = %s",
                    (generate_password_hash(nueva), request.usuario_actual["idcredencial"]))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
    return jsonify({"mensaje": "Clave actualizada. Vuelva a iniciar sesión."})
