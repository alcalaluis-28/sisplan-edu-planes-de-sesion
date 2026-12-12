"""Archivos de sesión fuera del directorio público de Flask."""
import os
import re
import uuid
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError
from .private_storage import private_directory, private_output, protect_permissions

from .private_storage import STATE_ROOT

CARPETA = STATE_ROOT / "uploads" / "sesiones"
LEGADO = Path(__file__).resolve().parent / "static" / "uploads" / "sesiones"
NOMBRE_VALIDO = re.compile(r"^[0-9a-f]{24}_[0-9a-f]{8}\.(?:png|jpg|jpeg)$")
MAX_BYTES_IMAGEN = 2 * 1024 * 1024
MAX_PIXELES = 16_000_000
Image.MAX_IMAGE_PIXELS = MAX_PIXELES


def nombre_imagen(referencia):
    if not isinstance(referencia, str):
        return None
    nombre = Path(referencia).name
    return nombre if NOMBRE_VALIDO.fullmatch(nombre) else None


def ruta_imagen(referencia):
    nombre = nombre_imagen(referencia)
    return CARPETA / nombre if nombre else None


def validar_imagen(archivo):
    extension = Path(archivo.filename or "").suffix.lower().lstrip(".")
    if extension not in {"png", "jpg", "jpeg"}:
        return "La imagen debe ser PNG o JPG."
    archivo.stream.seek(0, os.SEEK_END)
    tamano = archivo.stream.tell()
    archivo.stream.seek(0)
    if tamano == 0 or tamano > MAX_BYTES_IMAGEN:
        return "La imagen debe tener contenido y no superar los 2 MB."
    try:
        with Image.open(archivo.stream) as imagen:
            if imagen.format not in {"PNG", "JPEG"}:
                return "El contenido de la imagen no corresponde a PNG o JPG."
            if imagen.width * imagen.height > MAX_PIXELES or imagen.width > 5000 or imagen.height > 5000:
                return "La imagen supera las dimensiones permitidas."
            if (imagen.format == "PNG" and extension != "png") or (imagen.format == "JPEG" and extension == "png"):
                return "La extensión no coincide con la imagen."
            imagen.verify()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        return "La imagen no es válida."
    finally:
        archivo.stream.seek(0)
    return None


def guardar_imagen(archivo, mongo_id):
    extension = Path(archivo.filename).suffix.lower()
    private_directory(CARPETA)
    nombre = f"{mongo_id}_{uuid.uuid4().hex[:8]}{extension}"
    destino = CARPETA / nombre
    # Aplicar la orientación de cámara y quitar metadatos antes de almacenar.
    with Image.open(archivo.stream) as original:
        imagen = ImageOps.exif_transpose(original)
        with private_output(destino) as salida:
            if extension in (".jpg", ".jpeg"):
                imagen.convert("RGB").save(salida, format="JPEG", quality=90)
            else:
                imagen.save(salida, format="PNG")
    return nombre


def eliminar_imagen(referencia):
    ruta = ruta_imagen(referencia)
    if ruta is not None:
        ruta.unlink(missing_ok=True)


def mover_imagenes_anteriores():
    """Conserva imágenes antiguas mientras retira su ruta pública."""
    if not LEGADO.exists():
        return 0
    private_directory(CARPETA)
    movidos = 0
    for origen in LEGADO.iterdir():
        if not origen.is_file() or not NOMBRE_VALIDO.fullmatch(origen.name):
            continue
        destino = CARPETA / origen.name
        if destino.exists():
            if origen.read_bytes() == destino.read_bytes():
                origen.unlink()
                continue
            raise RuntimeError(f"Conflicto al migrar imagen {origen.name}")
        origen.replace(destino)
        protect_permissions(destino, 0o600)
        movidos += 1
    return movidos
