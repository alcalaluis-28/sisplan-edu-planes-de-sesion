"""Permisos privados cuando el sistema los admite y comprobación real de E/S."""
import errno
import logging
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path

from werkzeug.exceptions import ServiceUnavailable

log = logging.getLogger(__name__)
STATE_ROOT = Path(os.environ.get("SISPLAN_STATE_DIR") or Path(__file__).resolve().parents[1])


def protect_permissions(path, mode):
    """NTFS y algunos volúmenes montados permiten escribir pero rechazan chmod."""
    try:
        Path(path).chmod(mode)
    except OSError as exc:
        if exc.errno not in (errno.EPERM, errno.EACCES, errno.ENOTSUP, errno.EINVAL):
            raise
        log.warning("El volumen no permite ajustar permisos de %s: %s", path, exc)


def storage_failure(exc):
    log.error("No se pudo leer o escribir el almacenamiento privado", exc_info=exc)
    return ServiceUnavailable(
        'No se pudo guardar el archivo. Revise el permiso de lectura/escritura '
        'y el espacio disponible en la carpeta privada. Sus cambios se conservan; puede reintentar.'
    )


def private_directory(path):
    path = Path(path)
    try:
        path.mkdir(parents=True, exist_ok=True, mode=0o700)
        protect_permissions(path, 0o700)
        # chmod no demuestra acceso: comprobarlo con el usuario que ejecuta la app.
        with tempfile.TemporaryFile(dir=path) as probe:
            probe.write(b'sisplan'); probe.flush(); probe.seek(0)
            if probe.read() != b'sisplan':
                raise OSError('No se pudo verificar la lectura del archivo de prueba')
    except OSError as exc:
        raise storage_failure(exc) from exc
    return path


@contextmanager
def private_output(path):
    path = Path(path)
    created = False
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        created = True
        with os.fdopen(fd, 'wb') as stream:
            yield stream
            stream.flush(); os.fsync(stream.fileno())
        protect_permissions(path, 0o600)
        with path.open('rb') as stream:
            stream.read(1)
    except Exception as exc:
        if created:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                log.exception('No se pudo retirar un archivo incompleto: %s', path)
        if isinstance(exc, OSError):
            raise storage_failure(exc) from exc
        raise
