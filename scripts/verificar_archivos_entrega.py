"""Comprobación de archivos privados usando las referencias reales SQL/historial.

Solo lectura de datos; crea y retira una sonda de E/S en las carpetas privadas.
No requiere rutas del equipo original ni llama a IA.
"""
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from flask import Flask
from app.config import Config
from app.db_mysql import init_mysql, get_conn
from app.uploads import ruta_imagen, CARPETA
from app.approved_documents import DIRECTORY
from app.director_signature import IMAGE, CONFIG, expected_signature
from app.private_storage import private_directory

ROOT = Path(__file__).resolve().parents[1]


def verify():
    app = Flask(__name__)
    app.config.from_object(Config)
    init_mysql(app)
    for folder in (CARPETA, DIRECTORY, IMAGE.parent):
        private_directory(folder)
    documents = []
    review_pdfs = []
    conn = get_conn()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute('SELECT sesionjson FROM plansesion WHERE sesionjson IS NOT NULL')
        documents.extend(json.loads(row['sesionjson']) for row in cur.fetchall())
        cur.execute('SELECT contenido FROM sesion_eventos WHERE contenido IS NOT NULL')
        documents.extend(json.loads(row['contenido']) for row in cur.fetchall())
        cur.execute('SELECT pdf,paginas FROM revision_documentos')
        review_pdfs = cur.fetchall()
        cur.execute("SELECT c.idpersona,c.usuario,c.rol,p.nombres,p.apellidos FROM credenciales c JOIN personas p USING(idpersona) WHERE c.usuario='direccion.director'")
        director = cur.fetchone()
    finally:
        cur.close()
        conn.close()
    images = set()
    approvals = {}
    for document in documents:
        for image in document.get('imagenes', []) + document.get('adjuntos_registrados', []):
            images.add(image['id'])
        for blocks in document.get('bloques', {}).values():
            images.update(block['id'] for block in blocks if block.get('type') == 'image')
        stamp = document.get('aprobacion', {})
        if stamp.get('archivo'):
            for extension in ('pdf', 'docx'):
                approvals[stamp['archivo'] + '.' + extension] = stamp[extension + '_sha256']
    failures = []
    for name in images:
        path = ruta_imagen(name)
        if not path or not path.is_file():
            failures.append('Adjunto ausente: ' + name)
        else:
            try:
                from PIL import Image as Pillow
                with Pillow.open(path) as image:
                    image.verify()
            except OSError:
                failures.append('Adjunto ilegible: ' + name)
    for name, digest in approvals.items():
        if Path(name).name != name or not (DIRECTORY / name).is_file() or hashlib.sha256((DIRECTORY / name).read_bytes()).hexdigest() != digest:
            failures.append('Aprobación ausente o modificada: ' + name)
    for name in ('escudo.png', 'colegio.jpg', 'director.jpg', 'logo_plataforma.png',
                 'documentos/cabecera.png', 'documentos/inicio.png',
                 'documentos/desarrollo.png', 'documentos/cierre.png'):
        if not (ROOT / 'app/static/img' / name).is_file():
            failures.append('Recurso institucional ausente: ' + name)
    for name in ('app/static/fonts/Caveat-Regular.ttf',
                 'app/static/vendor/pdfjs/pdf.mjs', 'app/static/vendor/pdfjs/pdf.worker.mjs',
                 'templates_documentos/reporte_sesiones.xlsx'):
        if not (ROOT / name).is_file():
            failures.append('Recurso de exportación/revisión ausente: ' + name)
    import io
    from pypdf import PdfReader
    for review in review_pdfs:
        try:
            if len(PdfReader(io.BytesIO(review['pdf'])).pages) != review['paginas']:
                failures.append('La paginación de un PDF de revisión no coincide.')
        except Exception:
            failures.append('PDF de revisión ilegible.')
    if not director or not CONFIG.is_file() or not IMAGE.is_file():
        failures.append('Falta la identidad/configuración/firma de Dirección.')
    else:
        expected_signature(director)
    if failures:
        raise RuntimeError('\n'.join(failures))
    print(f'OK: {len(images)} imágenes referenciadas, {len(approvals)} documentos aprobados, {len(review_pdfs)} PDF de revisión, recursos de plantilla y vínculo de firma; lectura/escritura privadas correctas.')
    print('Ubicación resuelta desde la carpeta del proyecto; sin depender de /home/fernando ni del directorio de la terminal.')


if __name__ == '__main__':
    verify()
