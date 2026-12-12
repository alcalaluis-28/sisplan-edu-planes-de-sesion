# Demo institucional en Railway

Usa tres servicios en el mismo proyecto y entorno. Crea MySQL 8.0 y MongoDB 7
con sus volúmenes y red privada. Configura el servicio web desde el repositorio
de código y la rama de la demo. El `railway.toml` indica el comando de arranque
y la comprobación `/api/health`. La aplicación escucha en el puerto `PORT`
asignado por Railway.

## Variables del servicio web

- Configura `SISPLAN_STATE_DIR=/var/lib/sisplan` y monta un volumen en esa ruta.
- Genera un valor aleatorio para `SECRET_KEY`.
- Enlaza `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD` y
  `MYSQL_DATABASE` con los valores privados del servicio MySQL. Si usas la
  plantilla, los nombres de origen son `MYSQLHOST`, `MYSQLPORT`, `MYSQLUSER`,
  `MYSQLPASSWORD` y `MYSQLDATABASE`.
- Enlaza `MONGO_URI` con la URL privada del servicio MongoDB.
- Para probar Gemini, configura `AI_ENABLED=true`, `AI_PROVIDER=gemini`,
  `AI_MODEL` y `AI_API_KEY` en Variables de Railway.

Antes de abrir el enlace público, carga en el volumen del servicio web el
paquete institucional privado. Comprueba en la terminal que estás vinculado al
proyecto, al entorno y al servicio web de la demo.

```sh
railway volume files upload ./recursos-institucionales.tar.gz /recursos-institucionales.tar.gz
railway ssh
```

En la terminal del servicio web, descomprime y registra los recursos una vez
que el servicio haya inicializado el esquema:

```sh
tar -xzf "$SISPLAN_STATE_DIR/recursos-institucionales.tar.gz" -C "$SISPLAN_STATE_DIR"
python scripts/importar_padron.py --aplicar
python scripts/cuentas_institucionales.py preparar --aplicar
python scripts/registrar_firmas_docentes.py "$SISPLAN_STATE_DIR/private/firmas_origen"
python scripts/cuentas_institucionales.py activar direccion.director
```

Para la prueba, activa el docente que usará la demo con el mismo comando,
indicando su usuario. El sistema pide cambiar las contraseñas temporales al
ingresar. Después comprueba en Reportes que aparecen los 15 docentes y la
lista de sesiones comienza vacía. Genera el dominio HTTPS únicamente para el
servicio web. Prueba la aprobación y revisa ambas firmas en el PDF.

El paquete institucional se transfiere por privado. Contiene el padrón y las
firmas de origen. Las firmas se enlazan con los identificadores de la nueva
base al ejecutar los comandos de registro.
