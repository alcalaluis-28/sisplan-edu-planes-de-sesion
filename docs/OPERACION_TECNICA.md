# Operación técnica de SISPLAN EDU

## Datos y trazabilidad

MySQL conserva las cuentas, fichas, estados, versiones y acciones de revisión. El esquema inicial se aplica al crear el volumen MySQL. El backend ejecuta `db/migrate_p1.py` a `db/migrate_p8.py` antes de iniciar Flask. MongoDB replica el contenido de las fichas y puede ponerse al día con `docker compose exec -T backend python scripts/conciliar_sesiones.py`.

Cada envío confirmado conserva la versión del contenido y las huellas del Word y el PDF previsualizados. Las observaciones se asocian a la revisión correspondiente. Al aprobar, el sistema archiva ambas exportaciones en el almacenamiento local.

## Identidades y firmas institucionales

Arranca con `--publico --sin-demostracion` en una instalación vacía destinada al uso institucional. El responsable autorizado coloca el padrón en `data/padron_primaria_2026.json`. Debe tener los campos `fuente` y `docentes`. Cada docente requiere `clave`, `usuario`, `nombres` y `apellidos`. Las asignaciones usan `anio`, `grado` y `seccion`.

En `private/identidad_direccion.json` guarda un objeto con `clave` (identificador interno), `nombres`, `apellidos` y `fuente`. El usuario de Dirección es `direccion.director`. Coloca su firma autorizada en `private/firma_director.png`.

```sh
docker compose exec backend python scripts/importar_padron.py --aplicar
docker compose exec backend python scripts/cuentas_institucionales.py preparar --aplicar
docker compose exec backend python scripts/cuentas_institucionales.py listar
docker compose exec backend python scripts/cuentas_institucionales.py activar USUARIO_DEL_LISTADO
docker compose exec backend python scripts/registrar_firmas_docentes.py --help
docker compose exec backend python scripts/verificar_firmas.py
```

Activa cada cuenta autorizada desde una terminal interactiva y entrega la contraseña temporal solo a su titular. Vincula las firmas docentes con el comando de registro y los archivos locales autorizados. La comprobación de firmas contrasta las identidades y las huellas con MySQL.

El padrón, la configuración de Dirección, las firmas, los accesos, los adjuntos y los respaldos son datos locales. Conserva los volúmenes de MySQL y MongoDB y las carpetas `private/` y `uploads/` al respaldar una instalación.

## Comprobaciones

Con los servicios activos, consulta `/api/health` o usa `python scripts/verificar_sistema.py`. El script `verificar_conector_gemini.py` prueba el conector con transporte HTTPS simulado y funciona sin una clave de Gemini.

```sh
docker compose exec -T backend python scripts/verificar_conector_gemini.py
```

En un clon descartable con una demostración recién creada, verifica el flujo completo. La prueba cambia las claves iniciales de las cuentas ficticias y crea una ficha de prueba.

```sh
docker compose exec -T backend python scripts/verificar_firmas.py
docker compose exec -T backend python scripts/verificar_flujo_publico.py
```
