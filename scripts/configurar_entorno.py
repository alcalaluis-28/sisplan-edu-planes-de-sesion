"""Crea una configuración local con secretos aleatorios, sin sobrescribir .env."""
import argparse
import os
import secrets
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--port", type=int, default=5055)
args = parser.parse_args()
if not 1024 <= args.port <= 65535:
    parser.error("El puerto debe estar entre 1024 y 65535.")
path = Path(__file__).resolve().parents[1] / ".env"
uid = os.getuid() if hasattr(os, 'getuid') else 1000
gid = os.getgid() if hasattr(os, 'getgid') else 1000
content = (f"COMPOSE_PROJECT_NAME=sisplan_publico_{secrets.token_hex(6)}\nAPP_PORT={args.port}\n"
           f"APP_UID={uid}\nAPP_GID={gid}\n"
           f"SECRET_KEY={secrets.token_hex(32)}\n"
           f"MYSQL_ROOT_PASSWORD={secrets.token_hex(24)}\n"
           f"MYSQL_PASSWORD={secrets.token_hex(24)}\n"
           "AI_ENABLED=false\nAI_PROVIDER=gemini\nAI_MODEL=gemini-3.5-flash-lite\nAI_API_KEY=\n"
           "AI_DAILY_LIMIT_PER_USER=20\nAI_MONTHLY_LIMIT_PER_USER=300\n"
           "AI_TIMEOUT_SECONDS=45\nAI_MAX_OUTPUT_TOKENS=5000\n")
try:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
except FileExistsError:
    raise SystemExit(".env ya existe: se conserva. Edite APP_PORT si necesita otro puerto.")
with os.fdopen(fd, "w", encoding="utf-8") as f:
    f.write(content)
print(f".env creado con secretos aleatorios. Puerto local: {args.port}.")
