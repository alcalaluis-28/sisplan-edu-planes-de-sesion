"""Importa un directorio por usuario del padrón; no cambia sesiones ni claves."""
import argparse
import hashlib
import io
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PIL import Image, ImageOps
from flask import Flask
from app.config import Config
from app.db_mysql import init_mysql, get_conn
from app.private_storage import private_directory, private_output
from app.teacher_signature import DIRECTORY, REGISTRY, _registry


def register(source):
    roster = json.loads((Path(__file__).resolve().parents[1] / 'data/padron_primaria_2026.json').read_text())['docentes']
    known = {entry['usuario']: entry for entry in roster}
    files = sorted(source.iterdir())
    if any(not f.is_file() or f.suffix.lower() not in ('.png', '.jpg', '.jpeg') or f.stem not in known for f in files):
        raise ValueError('La carpeta contiene archivos ajenos al padrón o formatos no admitidos.')
    if len({f.stem for f in files}) != len(files):
        raise ValueError('Hay más de una firma para el mismo usuario.')
    conn = get_conn(); cur = conn.cursor(dictionary=True)
    prepared = {}
    try:
        for file in files:
            entry = known[file.stem]
            cur.execute("SELECT c.idpersona,p.nombres,p.apellidos FROM credenciales c JOIN personas p USING(idpersona) WHERE c.usuario=%s AND c.rol='docente'", (file.stem,))
            person = cur.fetchone()
            if not person or (person['nombres'], person['apellidos']) != (entry['nombres'], entry['apellidos']):
                raise ValueError('Identidad no coincidente: ' + file.stem)
            if file.stat().st_size > 8 * 1024 * 1024:
                raise ValueError('Firma demasiado grande: ' + file.name)
            with Image.open(file) as image:
                if image.format not in ('PNG', 'JPEG') or image.width * image.height > 20000000:
                    raise ValueError('Imagen de firma inválida: ' + file.name)
                image = ImageOps.exif_transpose(image).convert('RGBA')
                buffer = io.BytesIO(); image.save(buffer, format='PNG')
            data = buffer.getvalue(); digest = hashlib.sha256(data).hexdigest()
            prepared[str(person['idpersona'])] = (dict(idpersona=person['idpersona'], usuario=file.stem,
                nombre=person['nombres']+' '+person['apellidos'], sha256=digest), data)
    finally:
        cur.close(); conn.close()
    private_directory(DIRECTORY)
    # Validar el conjunto completo antes de publicar; conservar versiones viejas.
    entries = _registry()
    for ident, (entry, data) in prepared.items():
        target = DIRECTORY / (entry['sha256'] + '.png')
        if target.exists():
            if target.read_bytes() != data: raise ValueError('Archivo de firma alterado.')
        else:
            with private_output(target) as stream: stream.write(data)
        entries[ident] = entry
    import uuid
    temp = DIRECTORY / ('registro_' + uuid.uuid4().hex + '.tmp')
    with private_output(temp) as stream:
        stream.write(json.dumps({'version': 1, 'docentes': entries}, ensure_ascii=False, indent=2).encode())
    temp.replace(REGISTRY)
    print('Firmas registradas:', len(prepared), '; docentes sin archivo en esta carga:', len(roster)-len(prepared))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('carpeta', type=Path)
    args = parser.parse_args()
    app = Flask(__name__); app.config.from_object(Config); init_mysql(app)
    register(args.carpeta.resolve())
