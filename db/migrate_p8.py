"""Añade la bitácora de cuentas y revoca el acceso a cuentas de prueba y de Dirección anteriores."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from flask import Flask
from app.auth import DEMO_USERS, DIRECTOR_USERNAME
from app.config import Config
from app.db_mysql import get_conn, init_mysql

app = Flask(__name__)
app.config.from_object(Config)
init_mysql(app)
conn = get_conn()
cur = conn.cursor()
try:
    cur.execute('''CREATE TABLE IF NOT EXISTS cuenta_eventos (
        id INT AUTO_INCREMENT PRIMARY KEY,
        idactor INT NOT NULL,
        iddocente INT NOT NULL,
        usuario VARCHAR(50) NOT NULL,
        accion ENUM('crear','activar','desactivar','restablecer') NOT NULL,
        fecha DATETIME NOT NULL,
        FOREIGN KEY (idactor) REFERENCES personas(idpersona),
        FOREIGN KEY (iddocente) REFERENCES personas(idpersona),
        KEY ix_cuenta_eventos (iddocente,id)
    ) ENGINE=InnoDB''')
    cur.execute("""UPDATE credenciales SET estado='inactivo', auth_version=auth_version+1
        WHERE (usuario IN (%s,%s,%s,%s,%s) OR (rol='direccion' AND usuario <> %s))
        AND (estado IS NULL OR estado<>'inactivo')""", (*DEMO_USERS, DIRECTOR_USERNAME))
    conn.commit()
    print('P8: bitácora de cuentas disponible y accesos anteriores inhabilitados.')
finally:
    cur.close()
    conn.close()
