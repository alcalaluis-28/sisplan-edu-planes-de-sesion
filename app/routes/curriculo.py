"""Lectura del catálogo curricular del CNEB."""
from flask import Blueprint, jsonify, request

from ..auth import requiere_rol
from ..curriculum import catalogue


curriculo_bp = Blueprint("curriculo", __name__)


@curriculo_bp.route("/", methods=["GET"])
@requiere_rol("docente", "direccion")
def listar_curriculo():
    grado = request.args.get("grado", "").strip().casefold()
    area = request.args.get("area", "").strip().casefold()
    if len(grado) > 20 or len(area) > 100:
        return jsonify({"error": "Filtro curricular demasiado largo."}), 400

    catalogo = catalogue()
    items = [
        item for item in catalogo["items"]
        if not item.get('transversal') and (not grado or item["grado"].casefold() == grado)
        and (not area or item["area"].casefold() == area)
    ]
    return jsonify({
        "version": catalogo["version"],
        "estado": catalogo["estado"],
        "advertencia": catalogo["advertencia"],
        "items": items,
        "transversales": [i for i in catalogo['items'] if i.get('transversal') and (not grado or i['grado']==grado)],
        "incidencias": len(catalogo.get('incidencias',[])),
    })
