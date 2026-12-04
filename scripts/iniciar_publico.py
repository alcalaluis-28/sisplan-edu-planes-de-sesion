"""Arranque aislado para un clon público."""

import os
import re
import socket
import subprocess
import sys


def start_public(root, args, env_values):
    env_path = root / '.env'
    if not env_path.is_file():
        if args.detener:
            raise RuntimeError('Falta el .env de la instalación pública.')
        setup = [sys.executable, str(root / 'scripts/configurar_entorno.py')]
        if args.puerto is not None:
            setup += ['--port', str(args.puerto)]
        subprocess.run(setup, cwd=root, check=True)
    values = env_values()
    project = values.get('COMPOSE_PROJECT_NAME', '')
    if not re.fullmatch(r'sisplan_publico_[a-z0-9_]+', project):
        raise RuntimeError('El modo público requiere un proyecto propio sisplan_publico_*. Conserve el .env de la entrega privada.')

    port = args.puerto if args.puerto is not None else int(values.get('APP_PORT', '5055'))
    if not 1024 <= port <= 65535:
        raise RuntimeError('El puerto debe estar entre 1024 y 65535.')
    process_env = {**os.environ, **values, 'APP_PORT': str(port)}
    compose = [
        'docker', 'compose', '--project-directory', str(root), '--env-file', str(env_path),
        '-f', str(root / 'docker-compose.yml'), '-p', project,
    ]

    def run(*command, **options):
        return subprocess.run(compose + list(command), cwd=root, env=process_env, check=True, **options)

    if args.detener:
        run('stop')
        print('Instalación pública detenida. Se conservaron las bases y los archivos.')
        return

    try:
        with socket.socket() as listener:
            listener.bind(('127.0.0.1', port))
    except OSError:
        mapped = subprocess.run(compose + ['port', 'backend', '5000'], cwd=root,
                                env=process_env, text=True, capture_output=True)
        if mapped.returncode or mapped.stdout.strip() != f'127.0.0.1:{port}':
            raise RuntimeError(f'El puerto {port} está ocupado. Elija otro con --puerto.')

    if args.puerto is not None and str(port) != values.get('APP_PORT'):
        lines = env_path.read_text(encoding='utf-8-sig').splitlines()
        lines = [line for line in lines if line.split('=', 1)[0].strip() != 'APP_PORT']
        env_path.write_text('\n'.join([*lines, f'APP_PORT={port}']) + '\n', encoding='utf-8')

    run('up', '-d', '--build', '--wait', '--wait-timeout', '420')
    if not args.sin_demostracion:
        run('exec', '-T', 'backend', 'python', 'scripts/preparar_demostracion.py')
        print('Accesos iniciales: private/accesos_demostracion.txt. Cambie las contraseñas al ingresar.')
    print(f'Listo: http://127.0.0.1:{port}/')
