"""Arranque de un paquete privado de entrega con bases propias, sin sobreescrituras.

Python estándar; funciona desde cualquier carpeta y admite rutas con espacios.
No contiene secretos: los lee del .env privado del paquete.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
TRANSFER = ROOT / 'transferencia'


def env_values():
    values = {}
    for line in (ROOT / '.env').read_text(encoding='utf-8-sig').splitlines():
        if '=' in line and not line.lstrip().startswith('#'):
            key, value = line.split('=', 1)
            values[key.strip()] = value.strip().strip('\"\'')
    return values


def private_json(path, value):
    with path.open('w', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
    try:
        path.chmod(0o600)
    except OSError:
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--puerto', type=int, help='Puerto local; se guarda en el .env de esta entrega')
    parser.add_argument('--detener', action='store_true', help='Detener únicamente los contenedores de esta entrega')
    parser.add_argument('--publico', action='store_true', help='Iniciar una instalación pública local, sin restaurar respaldos')
    parser.add_argument('--sin-demostracion', action='store_true', help='Con --publico, iniciar sin crear cuentas de demostración')
    args = parser.parse_args()
    if args.publico:
        from iniciar_publico import start_public

        return start_public(ROOT, args, env_values)
    if args.sin_demostracion:
        parser.error('--sin-demostracion requiere --publico')
    values = env_values()
    project = values.get('COMPOSE_PROJECT_NAME', '')
    if not re.fullmatch(r'sisplan_entrega_[a-z0-9_]+', project):
        raise RuntimeError('Este instalador requiere el COMPOSE_PROJECT_NAME propio del paquete sisplan_entrega_*.')
    port = args.puerto if args.puerto is not None else int(values.get('APP_PORT', '5056'))
    if not 1024 <= port <= 65535:
        raise RuntimeError('El puerto debe estar entre 1024 y 65535.')
    # Fetch Standard, port-blocking: puertos >=1024 bloqueados por navegadores.
    blocked = {1719, 1720, 1723, 2049, 3659, 4045, 4190, 5060, 5061, 6000,
               6566, 6665, 6666, 6667, 6668, 6669, 6679, 6697, 10080}
    if port in blocked:
        raise RuntimeError(f'El puerto {port} está restringido por navegadores. Elija --puerto 5056 o --puerto 5057.')
    manifest = json.loads((TRANSFER / 'manifiesto.json').read_text(encoding='utf-8'))
    for name, digest in manifest['archivos'].items():
        path = ROOT / name
        if not path.resolve().is_relative_to(ROOT) or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise RuntimeError('Falta o cambió un archivo de la entrega: ' + name)
    process_env = {**os.environ, **values, 'APP_PORT': str(port)}
    if hasattr(os, 'getuid'):
        process_env.update(APP_UID=str(os.getuid()), APP_GID=str(os.getgid()))
    else:
        process_env.update(APP_UID='1000', APP_GID='1000')
    compose = ['docker', 'compose', '--project-directory', str(ROOT), '--env-file', str(ROOT / '.env'), '-f', str(ROOT / 'docker-compose.yml'), '-p', project]

    def run(arguments, **kwargs):
        return subprocess.run(arguments, cwd=ROOT, env=process_env, check=True, **kwargs)

    run(['docker', 'info', '--format', '{{.ServerVersion}}'], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    if args.detener:
        run(compose + ['stop'])
        print('Entrega detenida; bases y archivos conservados: ' + project)
        return
    try:
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', port))
    except OSError:
        mapped = subprocess.run(compose + ['port', 'backend', '5000'], cwd=ROOT, env=process_env, text=True, capture_output=True)
        if mapped.returncode or mapped.stdout.strip() != f'127.0.0.1:{port}':
            raise RuntimeError(f'Puerto {port} ocupado. Repita con --puerto {port + 1}; no se ha detenido ningún servicio ajeno.')

    marker = TRANSFER / 'instalacion_local.json'
    volumes = []
    for suffix in ('mysql_data', 'mongo_data'):
        found = subprocess.run(['docker', 'volume', 'inspect', project + '_' + suffix], env=process_env, capture_output=True)
        volumes.append(found.returncode == 0)
    restored = False
    if marker.exists():
        state = json.loads(marker.read_text(encoding='utf-8'))
        if state.get('id_entrega') != manifest['id_entrega'] or state.get('proyecto') != project:
            raise RuntimeError('El registro local pertenece a otra entrega/proyecto. No se restaurarán bases sobre esos datos.')
        restored = state.get('estado') == 'restaurada'
        if not restored:
            raise RuntimeError('La restauración anterior quedó incompleta. Conserve los registros y revise esa instalación antes de repetir.')
        if not all(volumes):
            raise RuntimeError('Faltan volúmenes de una entrega ya instalada. No se mezclarán copias antiguas con una base nueva.')
    elif any(volumes):
        raise RuntimeError('Ya existen volúmenes con este nombre sin registro de entrega. Use un nuevo COMPOSE_PROJECT_NAME sisplan_entrega_*; no se borran ni sobrescriben.')

    if args.puerto is not None:
        path = ROOT / '.env'
        lines = path.read_text(encoding='utf-8-sig').splitlines()
        lines = [line for line in lines if not line.startswith('APP_PORT=')]
        lines.append('APP_PORT=' + str(port))
        path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    if not restored:
        private_json(marker, {'id_entrega': manifest['id_entrega'], 'proyecto': project, 'estado': 'iniciada'})
        print('Iniciando bases propias de la entrega...', flush=True)
        run(compose + ['up', '-d', '--wait', '--wait-timeout', '180', 'mysql', 'mongo'])
        print('Restaurando sesiones y cuentas en las bases nuevas...', flush=True)
        with (TRANSFER / 'mysql.sql').open('rb') as stream:
            run(compose + ['exec', '-T', 'mysql', 'sh', '-c', 'MYSQL_PWD="$MYSQL_PASSWORD" exec mysql --default-character-set=utf8mb4 -u "$MYSQL_USER" "$MYSQL_DATABASE"'], stdin=stream, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        with (TRANSFER / 'mongo.archive').open('rb') as stream:
            run(compose + ['exec', '-T', 'mongo', 'mongorestore', '--archive', '--nsInclude=sisplan_edu_nosql.*'], stdin=stream, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        private_json(marker, {'id_entrega': manifest['id_entrega'], 'proyecto': project, 'estado': 'restaurada'})
    print('Arrancando SISPLAN con su configuración de entrega...', flush=True)
    run(compose + ['up', '-d', '--build', '--wait', '--wait-timeout', '180', 'backend'])
    run(compose + ['exec', '-T', 'backend', 'python', 'scripts/verificar_archivos_entrega.py'])
    print(f'Listo: http://127.0.0.1:{port}/', flush=True)
    print('Accesos iniciales: archivo ACCESOS_PRIVADOS.txt junto a la guía del paquete.')
    print('En siguientes arranques se conservan las bases y las contraseñas ya cambiadas.')


if __name__ == '__main__':
    try:
        main()
    except (RuntimeError, OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        if isinstance(exc, subprocess.CalledProcessError):
            message = 'Falló un comando de Docker. Revise docker compose ps/logs desde la carpeta de entrega; el registro local evita repetir una restauración sobre datos existentes.'
        else:
            message = str(exc)
        print('ERROR: ' + message, file=sys.stderr)
        raise SystemExit(1)
