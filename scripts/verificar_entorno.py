"""Verifica herramientas y configuración sin iniciar ni detener servicios."""
import argparse
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--en-ejecucion", action="store_true", help="Omite exigir que el puerto esté libre")
args = parser.parse_args()
errors = []
print(f"Python {sys.version.split()[0]}")
if not shutil.which("docker"):
    errors.append("Docker no está instalado o no está en PATH.")
else:
    for label, command in [
        ("Docker cliente", ["docker", "--version"]),
        ("Docker servidor", ["docker", "info", "--format", "{{.ServerVersion}}"]),
        ("Compose", ["docker", "compose", "version"]),
        ("Configuración Compose", ["docker", "compose", "config", "--quiet"]),
    ]:
        try:
            result = subprocess.run(command, cwd=root, capture_output=True, text=True, timeout=30)
            if result.returncode:
                errors.append(f"{label}: no disponible o configuración inválida; compruebe permisos y .env.")
            else:
                print(f"OK {label}")
        except (OSError, subprocess.TimeoutExpired):
            errors.append(f"{label}: no respondió.")
values = {}
if (root / ".env").exists():
    for line in (root / ".env").read_text().splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip()
else:
    errors.append("Falta .env. Ejecute python3 scripts/configurar_entorno.py.")
try:
    port = int(os.environ.get("APP_PORT", values.get("APP_PORT", "5055")))
    if not 1024 <= port <= 65535:
        raise ValueError
    if not args.en_ejecucion:
        with socket.socket() as sock:
            try:
                sock.bind(("127.0.0.1", port))
                print(f"OK puerto {port} disponible")
            except OSError:
                errors.append(f"Puerto {port} ocupado. Cambie APP_PORT o revise el proceso según el README.")
except ValueError:
    errors.append("APP_PORT debe ser un entero entre 1024 y 65535.")
free = shutil.disk_usage(root).free / 1024 ** 3
print(f"Espacio libre: {free:.1f} GiB. Referencia para desarrollo: 5 GiB disponibles.")
for error in errors:
    print("ERROR " + error)
raise SystemExit(1 if errors else 0)
