# SISPLAN EDU

**Planificación, revisión y seguimiento de sesiones de aprendizaje de Educación Primaria.**

SISPLAN EDU nació como Proyecto de Innovación y/o Mejora de SENATI. Reúne la elaboración de fichas por el docente, la revisión por Dirección y el archivo de las versiones aprobadas. Su catálogo del Currículo Nacional de la Educación Básica (CNEB) cubre de 1.º a 6.º de primaria.

| Módulo | Funcionalidad |
| --- | --- |
| Planificación | Borradores con autoguardado, duplicación, reutilización de apartados y editor con formato e imágenes. |
| Currículo | Competencias, capacidades y desempeños por área y grado, con competencias transversales y referencias versionadas. |
| Asistencia | Plantilla editable y propuestas de Google Gemini cuando el responsable habilita el servicio. |
| Revisión | Vista previa, observaciones ancladas al PDF, reenvío, historial y aprobación por Dirección. |
| Documentos y reportes | Fichas Word y PDF, firmas gráficas configurables y reportes filtrables en Excel y PDF. |
| Administración | Accesos por rol, gestión de cuentas docentes, notificaciones y bitácora. |

```mermaid
flowchart LR
    B[Borrador] -->|Docente confirma el PDF y envía| P[Pendiente]
    P -->|Dirección deja observaciones| O[Observada]
    O -->|Docente corrige y reenvía| P
    P -->|Dirección aprueba| A[Aprobada]
```

## Instalación pública

Necesitas Git, Docker Desktop o Docker Engine en ejecución, Docker Compose con soporte para `up --wait`, Python 3.9 o posterior y el puerto local 5055 libre. La primera construcción requiere acceso a los registros de imágenes y paquetes.

```powershell
git clone https://github.com/alcalaluis-28/sisplan-edu-planes-de-sesion.git
cd sisplan-edu-planes-de-sesion
python scripts/iniciar_entrega.py --publico
```

Puedes usar `py` en Windows o `python3` en Linux y macOS si ese es el ejecutable disponible. El instalador genera un `.env` con secretos aleatorios, crea un proyecto Compose independiente y aprovisiona dos cuentas ficticias con firmas de demostración. Abre **http://127.0.0.1:5055**, consulta los accesos iniciales en `private/accesos_demostracion.txt` y cambia cada contraseña al ingresar.

Usa `--puerto 5057` al arrancar si el puerto está ocupado. La opción `--sin-demostracion` omite la creación de identidades ficticias en una instalación nueva. La [guía técnica](docs/OPERACION_TECNICA.md) describe cómo configurar las cuentas y firmas institucionales.

```powershell
python scripts/verificar_sistema.py
python scripts/iniciar_entrega.py --publico --detener
```

Si usaste otro puerto, pasa `--url http://127.0.0.1:5057` a la comprobación. El comando de detención conserva los volúmenes y archivos locales. Puedes consultar las comprobaciones de diagnóstico y las pruebas de integración en la [guía técnica](docs/OPERACION_TECNICA.md).

### Entrega privada

Desde la carpeta del paquete institucional autorizado, usa `py scripts/iniciar_entrega.py` para iniciar y `py scripts/iniciar_entrega.py --detener` para detener. Ese modo requiere el manifiesto, la configuración y los recursos privados del paquete. El modo público funciona con sus propios volúmenes y genera sus insumos de demostración localmente.

## Google Gemini

La asistencia está desactivada de forma predeterminada. Para habilitarla, configura `AI_ENABLED=true`, `AI_PROVIDER=gemini`, `AI_API_KEY` y un `AI_MODEL` disponible para tu cuenta en el `.env` local. Aplica los cambios con `docker compose up -d --wait backend`. El docente revisa las propuestas antes de aplicarlas. Los cupos locales se configuran con `AI_DAILY_LIMIT_PER_USER` y `AI_MONTHLY_LIMIT_PER_USER`.

## Estructura

| Ruta | Contenido |
| --- | --- |
| [app/](app/) | Flask, API, flujo de sesiones, plantillas y recursos web. |
| [data/](data/) | Catálogos curriculares en JSON. |
| [db/](db/) | Esquema y migraciones MySQL. |
| [scripts/](scripts/) | Instalación, gestión institucional y comprobaciones. |
| [templates_documentos/](templates_documentos/) | Plantilla de reportes Excel. |
| [docs/](docs/) | Operación, configuración institucional y pruebas. |

MySQL 8.0 conserva los datos principales y MongoDB 7.0 mantiene una réplica de las sesiones. LibreOffice convierte Word a PDF y ReportLab genera los reportes PDF. Compose expone Flask en la interfaz local y mantiene las bases en su red interna.
