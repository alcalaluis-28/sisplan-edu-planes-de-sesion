from flask import Blueprint, render_template
from werkzeug.exceptions import NotFound

views_bp = Blueprint("views", __name__)

@views_bp.get("/")
def login_page():
    return render_template("login.html")

@views_bp.get("/<role>")
@views_bp.get("/<role>/<section>")
def workspace(role,section="inicio"):
    sections={"docente":{"inicio","sesiones","buscar","nueva","reportes"},
              "direccion":{"inicio","sesiones","observaciones","aprobaciones","reportes","usuarios"}}
    if role not in sections or section not in sections[role]:raise NotFound()
    return render_template("piloto.html",role=role,section=section,idplan=None)

@views_bp.get("/<role>/sesion/<int:idplan>")
def session_page(role,idplan):
    if role not in ("docente","direccion"):raise NotFound()
    return render_template("piloto.html",role=role,section="editor",idplan=idplan)
