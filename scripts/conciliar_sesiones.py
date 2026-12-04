"""Reintento manual/operativo de la copia Mongo; no altera el contenido SQL."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app import create_app
from app.session_store import reconcile
app=create_app()
with app.app_context():
    print(f'Sesiones sincronizadas: {reconcile(1000)}')
