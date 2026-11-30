# 0012. Entrega: contenedor, CI en seis trabajos y Render solo si el CI pasa

Estado: propuesto; modificado por 0016 (agrega los trabajos `secrets` y `pip-audit` al CI)

## Contexto

El producto se publica en Render (plan free) desde un repositorio de GitHub. Los ingenieros deben ver cada
etapa del pipeline, nada se debe publicar si una etapa falla, y ningún secreto puede quedar en el repositorio.

## Decisión

- `Dockerfile` sobre `python:3.12-slim`, con un usuario sin privilegios y `WORKDIR` en la raíz del producto.
  `CMD` en forma de shell: `uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}`. `.dockerignore` deja fuera
  `.env`, `tests/`, `e2e/` y los cachés.
- `.github/workflows/ci.yml` corre en cada push y en cada pull request. La decisión original eran cuatro trabajos
  encadenados; el ADR 0016 agrega dos al principio, y hoy son seis:
  - `secrets` (gitleaks sobre todo el historial) y `pip-audit` (`pip-audit -r requirements.txt`) corren en
    paralelo.
  - `style` (pylint, 88 columnas) necesita a los dos (`needs: [secrets, pip-audit]`).
  - Sigue la cadena con `needs`: `style` -> `unit` (pytest y BDD, cobertura de 80 % o más) -> `e2e` (Playwright
    con `fake` y una clave de ejemplo puesta en `API_KEYS` y en `E2E_API_KEY`) -> `docker` (`docker build`).
- `render.yaml`: un servicio web que se llama igual que el repositorio, con `runtime: docker`, `plan: free`,
  `healthCheckPath: /health` y `autoDeployTrigger: checksPass`. Variables fijas: `ENVIRONMENT=production`,
  `MODEL_PROVIDER=gateway`, `HIDE_INPUTS=true` y `HIDE_OUTPUTS=true`. `API_KEYS`, `CF_ACCOUNT_ID` y
  `CF_API_TOKEN` van con `sync: false`.
- Las variables opcionales y secretas (`LANGSMITH_API_KEY` y `CF_AIG_TOKEN`) no van en el Blueprint. Render
  exige un valor para cada `sync: false`, así que la persona las agrega en Render > Environment si las usa.
- `scripts/smoke.py <url>` lee la clave de `SMOKE_API_KEY`. Comprueba `/health` 200, `/ask` sin clave 401 y
  `/ask` con clave 200. Imprime `[OK]` o `[FAIL]` en cada una y sale con código 1 si alguna falla.

## Consecuencias

- Render publica solo commits con el CI en verde. La compliance (ADR 0011) es la última barrera: si falta un
  secreto, el contenedor no arranca y el servicio anterior sigue vivo.
- La imagen instala `requirements.txt` completo, así que lleva también las librerías de pruebas. Es más grande,
  a cambio de un solo archivo de dependencias.
- El nombre del servicio depende del repositorio: `deploy` lo recibe de la persona y no lo inventa.
