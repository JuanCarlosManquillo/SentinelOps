# SentinelOps

**Un "detective de guardia" para tus servicios.** Cuando una aplicación empieza a fallar
(errores, lentitud), SentinelOps se da cuenta, junta las señales relacionadas en un solo
**incidente**, propone **causas probables con evidencias** y te lo explica en lenguaje claro.

## ¿Qué problema resuelve?

Cuando algo se rompe en producción, el equipo suele ahogarse en miles de logs y alertas
sueltas. Cuesta ver *qué pasó*, *desde cuándo* y *por qué*. SentinelOps automatiza ese
trabajo de detective:

- **Detecta** cuándo un servicio se sale de lo normal (muchos errores o latencia alta).
- **Agrupa** las señales relacionadas en un incidente (en vez de 500 alertas, uno solo).
- **Diagnostica** causas probables —p. ej. "un despliegue reciente"— **siempre apuntando a
  eventos concretos** como prueba. Nunca inventa.
- **Explica** el incidente en un párrafo entendible y arma su **línea de tiempo**.
- **Se autoevalúa**: mide su propia precisión contra incidentes conocidos, para que las
  cifras sean honestas.

## ¿Cómo funciona? (en 4 pasos)

```
1. Recibe eventos   →   2. Detecta anomalías   →   3. Las agrupa en     →   4. Diagnostica y
   (logs, latencias,       por ventanas de            incidentes             explica con
    errores HTTP)          tiempo                      relacionados           evidencias
```

La recepción es inmediata (responde al toque); el análisis corre aparte, en un **worker**,
así la entrada de datos nunca se frena.

## Importante: ¿cómo le llegan los datos?

SentinelOps **no "entra" a una web a leer sus logs** (eso necesitaría acceso a sus
servidores). Es un **receptor**: la aplicación que vigilas (o un agente) le **envía** su
telemetría a `POST /api/v1/events` (o vía OpenTelemetry a `/api/v1/otlp/logs`).

Para probarlo contra una **página real desde afuera**, incluimos una **sonda** que mide una
URL (su código HTTP y su latencia) y manda esos datos como eventos:

```bash
python scripts/probe_url.py https://tu-sitio.com --times 90 --api-key <clave>
```

> Si el sitio está sano (todo 200, rápido), no habrá incidentes: no hay nada malo que
> detectar. Los incidentes aparecen cuando el sitio falla o se pone lento.

## Pruébalo en 2 minutos

```bash
# 1) Instalar
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

# 2) Ver el sistema completo sobre datos de ejemplo (detecta 3 incidentes con sus causas)
python -m sentinelops.worker --demo

# 3) Ver el informe de autoevaluación (precisión, recall, acierto de causa...)
python scripts/run_evaluation.py --seeds 10
```

Con la API y base de datos reales (Docker):

```bash
cp .env.example .env                 # define un POSTGRES_PASSWORD
docker compose up --build -d
# crear una clave de acceso:
docker compose exec api python scripts/create_api_key.py --name demo \
    --scopes events:write incidents:read incidents:write
# explorar y probar todo desde el navegador:
#   http://127.0.0.1:8000/docs
```

Flujo para ver incidentes reales por la API: **enviar eventos** (con la sonda o `POST
/events`) → **correr el worker** (`sentinelops-worker`) → consultar `GET /api/v1/incidents`,
su `/timeline` y su `/explanation`.

## La API (resumen)

| Endpoint | Para qué |
| --- | --- |
| `POST /api/v1/events` | Enviar eventos (logs, métricas, errores HTTP) |
| `POST /api/v1/otlp/logs` | Enviar telemetría en formato OpenTelemetry |
| `POST /api/v1/probe` | Monitorear una URL pública (el servidor la sondea y crea el incidente) |
| `POST /api/v1/deployments` | Registrar un despliegue (ayuda al diagnóstico) |
| `GET /api/v1/incidents` | Listar incidentes (con filtros y paginación) |
| `GET /api/v1/incidents/{id}` | Detalle de un incidente con sus hipótesis |
| `GET /api/v1/incidents/{id}/timeline` | Su línea de tiempo (eventos, anomalías, despliegues, cambios de estado) |
| `GET /api/v1/incidents/{id}/explanation` | Explicación en texto (determinista; LLM opcional) |
| `PATCH /api/v1/incidents/{id}` | Cambiar su estado (abierto → investigando → resuelto) |
| `POST .../hypotheses/{id}/feedback` | El operador marca una hipótesis como acertada o no |

Todas las rutas de datos piden la cabecera `X-API-Key`.

## Interfaz web (consola)

Además de la API, el proyecto incluye una **consola web en Angular** (carpeta `frontend/`)
para usar SentinelOps sin leer JSON: ver incidentes, su **línea de tiempo** y su
**explicación**, cambiar su estado, valorar hipótesis y **monitorear una URL** con un clic.

**¿Por qué una interfaz aparte?** El backend es el cerebro (detecta y diagnostica) y se usa
por API; la consola es la "cara" para personas. Viven en el mismo repositorio (monorepo)
pero son independientes: la consola solo **consume** la API.

### Cómo levantarla

Necesitas **Node.js 20+** y el **Angular CLI** (`npm i -g @angular/cli`).

```bash
# 1) Backend corriendo con CORS habilitado para la consola. En tu .env agrega la línea:
#       SENTINELOPS_CORS_ORIGINS=["http://localhost:4200"]
docker compose up -d --build --force-recreate      # --force-recreate: que tome el CORS nuevo

# 2) Frontend
cd frontend
npm install        # solo la primera vez
ng serve
#   -> abre  http://localhost:4200   (usa "localhost" exacto, no 127.0.0.1:4200)
```

En la consola:

1. **Login:** pon la **URL del backend** (`http://127.0.0.1:8000`) y una **API key** con el
   scope `incidents:read`.
   *(Ojo: esa URL es la de SentinelOps, **no** la página que quieres vigilar.)*
2. **Monitorear una URL:** botón **"+ Monitorear URL"** → pega la página a vigilar
   (p. ej. `https://httpstat.us/503`, que siempre falla) → en ~1-2 min aparece su incidente.

> **¿Por qué el monitoreo lo hace el servidor?** El navegador no puede sondear otros dominios
> (lo bloquea CORS). Por eso el botón llama a `POST /api/v1/probe`, y es el **backend** quien
> mide la URL. Solo acepta URLs **http/https públicas** (bloquea direcciones internas, por
> seguridad anti-SSRF).

## Arquitectura (para quien programa)

Monolito modular con **arquitectura hexagonal**: el dominio no depende de FastAPI ni de la
base de datos (lo verifica `import-linter` en CI). La API solo valida y guarda; el análisis
corre en un worker por ventanas de tiempo.

```
src/sentinelops/
├── domain/        entidades inmutables, objetos valor, puertos (Protocol)
├── detection/     detectores de anomalías (umbral, z-score robusto, EWMA)
├── correlation/   agrupación de anomalías en incidentes (incluye dependencias)
├── diagnosis/     reglas de hipótesis con evidencias
├── evaluation/    métricas de precisión/recall sobre datos etiquetados
├── explanation/   redacción del incidente (determinista + LLM opcional)
├── application/   casos de uso: ingest, analyze
├── ingestion/     generador sintético, redacción de secretos, receptor OTLP, sonda web
├── persistence/   modelos y repositorios SQLAlchemy
├── api/           FastAPI: rutas, esquemas, auth, errores, middleware
├── bootstrap.py   composición de dependencias
└── worker.py      análisis por ventanas

frontend/          consola web en Angular (ver sección "Interfaz web")
```

**Stack:** Python 3.12 · FastAPI · Pydantic v2 · SQLAlchemy 2 (async) · PostgreSQL 16 ·
Alembic · Docker · **Angular** (frontend). El diseño completo y las decisiones (ADR) están
en `docs/`.

## Seguridad

| Control | Dónde |
| --- | --- |
| API key por cliente (SHA-256) con scopes (401/403) | `api/auth.py` |
| Esquema estricto: campos desconocidos o fechas sin zona → 422 | `api/schemas.py` |
| Límite de 500 eventos y de tamaño de cuerpo → 413 | `api/middleware.py` |
| Rechazo de fechas futuras (> 5 min) o muy antiguas (> 7 días) | `application/ingest.py` |
| Redacción de secretos antes de guardar | `ingestion/redaction.py` |
| Ingesta idempotente por `event_id` | `persistence/repositories.py` |
| Errores RFC 9457 sin filtrar datos ni trazas | `api/errors.py` |
| Contenedor sin root, multi-stage, solo lectura | `Dockerfile`, `compose.yaml` |

## Calidad

`ruff`, `mypy --strict`, `bandit`, `pip-audit`, `gitleaks` e `import-linter`, con cobertura
de ramas ≥ 80 %, todo en CI (GitHub Actions).

## Estado y limitaciones

Funcionalidad completa (ingesta, detección estadística, correlación con dependencias,
diagnóstico, timeline, evaluación, feedback del operador, receptor OTLP, explicación con
LLM opcional y **consola web en Angular**). Pendientes honestos:

- Los **datos sintéticos** son más limpios que los reales.
- El **LLM** de explicaciones va **apagado por defecto** (necesita un modelo local como
  Ollama); sin él se usa la redacción determinista.
- Las **trazas OpenTelemetry** propias del servicio y las **pruebas de carga** quedan como
  mejora: hay esqueleto, pero el rendimiento aún no se ha medido formalmente.
- Un solo inquilino; sin rotación automática de claves.
