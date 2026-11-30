# Fase 1 — Rama, carpeta `reto/`, copia de línea base y `.ai/`

## Qué se hizo
- `reto-4` avanzada en fast-forward a `origin/main` (`b9395ce`).
- `sesion04/` copiada a `reto/`, sin `.venv`, `output` ni cachés. `reto/product/` conserva su `.git`
  (`josemtzco/hr-assistant`, privado), así `publish.py` hace push al repo que ya existe sin cambios.
- `reto/scripts/snapshot.py`: copia `product/` a `reto/hr-assistant/` sin `.git`, `.env`, `.venv`, cachés ni
  `.coverage`. Si algo tiene forma de secreto (que no sea un valor de ejemplo), no copia nada y nunca imprime el
  valor. Tiene 7 pruebas en `reto/tests/test_snapshot.py`.
- La copia de **línea base** (el producto de la sesión 4) está en `reto/hr-assistant/`: 62 archivos.
- `.ai/00-idea.md`, `01-analisis.md`, `02-plan.md` y 4 decisiones nuevas en `decisiones.md`.

## Archivos tocados
- `reto/**` (nuevo, copiado de `sesion04/`)
- `reto/scripts/snapshot.py`
- `reto/tests/test_snapshot.py`
- `reto/hr-assistant/**`
- `.ai/*`

## Desviaciones del plan y por qué
- El escáner de secretos marcaba como secretos valores de ejemplo de la documentación y de las pruebas
  (`API_KEYS=local:mi-clave-local`, `short-key-01`, `lsv2-secret-value`). Se agregó una lista de palabras de
  ejemplo; la decisión está registrada.
- Se agregó `reto/product` a `safe.directory` de git (global), como ya estaba `sesion04/product`. Sin eso, git
  rechaza el repo copiado ("dubious ownership").

## Cómo probarlo a mano
```bash
cd reto
uv run python -m verification unit
uv run python -m pytest -q tests/test_snapshot.py
uv run python scripts/snapshot.py
```

## Comprobaciones ejecutadas (comando → resultado)
- `git merge --ff-only origin/main` → fast-forward a `b9395ce`.
- `uv run python -m verification unit` → `[OK] unit`: 160 pruebas, cobertura 97.79 %.
- `uv run python -m pytest tests/test_snapshot.py` → 7 pasaron.
- `uv run python scripts/snapshot.py` → `[OK] snapshot: 62 archivos en hr-assistant/`; sin `.env` ni `.git`.
- `git check-ignore reto/product reto/.venv` → ignorados; `reto/hr-assistant/app/main.py` → se rastrea.

## Pendientes descubiertos
- `tests/test_qa.py::test_emojis_loose_markdown_and_missing_readme_are_reported` **ya falla en `sesion04/`**: el
  orden de la lista de `qa.problems` no coincide con el esperado. Está fuera del alcance de esta fase. Se propone
  corregirlo en la fase 2, que es la que toca la verificación de la fábrica.
