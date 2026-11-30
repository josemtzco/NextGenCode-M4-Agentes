# Arquitectura del HR Assistant

Asistente de Recursos Humanos que responde preguntas sobre empleados. Es una API FastAPI sin estado. Los datos son
de solo lectura, en `data/employees.json`, y el modelo está detrás de una interfaz (`complete(messages)`).

- Desde la sesión 2 cada petición lleva un `request_id`, deja un log JSON por evento, alimenta `GET /metrics` y,
  si se enciende, deja trazas en LangSmith.
- Desde la sesión 3 hay un modelo real (Workers AI por AI Gateway, `MODEL_PROVIDER=gateway`) y cuatro palancas
  de costo: enrutamiento por regla, ventana de historial, tope de salida y caché del gateway.
- Desde la sesión 4, `/ask` y `/metrics` piden una clave por cliente (`X-API-Key`) con límite de peticiones, la
  compliance se revisa al arrancar y Render publica solo si pasa el CI.
- En el reto, un **supervisor** reparte la pregunta entre dos **especialistas** con mínimo privilegio (una
  herramienta cada uno), un **revisor** determinista valida la respuesta, las llamadas al modelo tienen
  **reintentos y modelo de respaldo**, la entrada y la salida se protegen contra **datos personales** e
  **inyección**, las claves tienen **scopes** y una **caché de respuestas** evita repetir preguntas. Con
  `MULTI_AGENT=false` el producto responde como en la sesión 4.

## Componentes

```mermaid
flowchart LR
    U[Personal de RH] --> W["Página web<br/>static/index.html<br/>data-testid=agents"]
    M[Monitor] -- "GET /metrics<br/>scope metrics" --> AC
    W -- "POST /ask + X-API-Key<br/>scope ask" --> AC
    subgraph API["main.py create_app()"]
        AC["Acceso<br/>401, 403 por scope, 429"] --> G["guardrails.py<br/>quita Cc y Cf<br/>heurística de inyección"]
        G --> PI["pii.py<br/>entrada: redact o block"]
        PI --> CA["answer_cache.py<br/>LRU con TTL"]
        CA -- "fallo de caché" --> RT["router.py<br/>MODEL_SMALL o MODEL_LARGE"]
        RT --> SV["supervisor.py<br/>regla o clasificación"]
        SV --> EA["employee_agent<br/>solo get_employee"]
        SV --> DA["department_agent<br/>solo search_by_department"]
        EA --> RV["reviewer.py<br/>empty, truncated,<br/>ungrounded_id"]
        DA --> RV
        RV --> PO["pii.py<br/>salida: siempre redact"]
        PO --> CA
    end
    SE["security.py<br/>ApiKeys con scopes<br/>RateLimiter"] --> AC
    EA --> D["directory.py<br/>solo lectura"]
    DA --> D
    D --> J[("data/employees.json")]
    SV -- "solo si la regla no decide" --> RS
    EA --> RS["resilience.py<br/>reintentos y respaldo"]
    DA --> RS
    RS --> L["llm.py<br/>FakeModel o GatewayModel<br/>prompts.py por papel"]
    L -. "gateway" .-> GW[(Cloudflare AI Gateway<br/>Workers AI)]
    API --> O["observability.py<br/>log JSON, audit,<br/>agent_run, Metrics"]
    O --> S[("stdout")]
    T["tracing.py<br/>ask, supervisor,<br/>especialistas, reviewer"] -. "si LANGSMITH_TRACING" .-> LS[(LangSmith)]
```

| Componente | Archivo | Qué hace |
| --- | --- | --- |
| Supervisor | `app/supervisor.py` | Regla sin modelo; si no decide, clasifica con `MODEL_SMALL`; une respuestas y suma totales |
| Especialistas | `app/specialists.py`, `app/agent.py` | Un `Agent` con nombre y una herramienta, creado en cada petición; otra herramienta se trata como desconocida |
| Revisor | `app/reviewer.py` | Valida la respuesta final sin modelo y la cambia por el mensaje seguro si no está sustentada |
| PII y guardrails | `app/pii.py`, `app/guardrails.py` | Limpieza, redacción o bloqueo de datos personales, heurística de inyección |
| Caché | `app/answer_cache.py` | Respuestas de preguntas sueltas, sin PII y aprobadas por el revisor |
| Modelos | `app/llm.py`, `app/resilience.py`, `app/prompts.py`, `_ModelPool` en `app/main.py` | Interfaz, un modelo por papel y por nombre, reintentos, respaldo y un prompt por papel |
| Trazas y métricas | `app/tracing.py`, `app/observability.py` | Árbol por petición, `agent_run` por agente y `/metrics` |

## Una pregunta `rule:both`

Pregunta: «¿EMP-0004 trabaja en Tecnología?». Tiene un id y un departamento conocido, así que la regla delega en
los dos especialistas sin llamar al modelo, y los dos corren al mismo tiempo.

```mermaid
sequenceDiagram
    participant W as Página web
    participant API as /ask
    participant SEC as guardrails y pii
    participant C as Caché
    participant SV as supervisor
    participant EA as employee_agent
    participant DA as department_agent
    participant RS as resilience y llm
    participant RV as reviewer
    W->>API: POST /ask con X-API-Key
    API->>API: 401, 403 o 429 si aplica
    API->>SEC: limpiar Cc y Cf, PII de entrada, inyección
    SEC-->>API: pregunta limpia y redactada
    API->>C: buscar (sin historial y sin PII)
    C-->>API: fallo
    API->>SV: pregunta, model y route del enrutador
    SV->>SV: regla: id y departamento, rule:both
    SV->>API: audit delegation employee_agent
    SV->>API: audit delegation department_agent
    par hilo 1 con copy_context
        SV->>EA: run(pregunta)
        EA->>RS: complete
        RS-->>EA: tool get_employee
        EA->>EA: get_employee EMP-0004 y audit tool_call
        EA->>RS: complete con el resultado
        RS-->>EA: answer
    and hilo 2 con copy_context
        SV->>DA: run(pregunta)
        DA->>RS: complete
        RS-->>DA: tool search_by_department
        DA->>DA: search_by_department Tecnología y audit tool_call
        DA->>RS: complete con el resultado
        RS-->>DA: answer
    end
    SV-->>API: empleados primero, luego departamentos, unidas con salto de línea
    API->>RV: respuesta y salidas de herramientas
    RV-->>API: review passed true
    API->>SEC: PII de salida
    API->>C: guardar (review passed)
    API->>API: agent_run por agente y resumen agent ask
    API-->>W: answer, agents_used, supervisor_route rule:both, review
```

Si un especialista agota reintentos y respaldo, `ModelUnavailable` sale del hilo y la petición responde `502`.

## Despliegue

```mermaid
flowchart LR
    G[Push o pull request] --> SEC1[secrets<br/>gitleaks, historial completo]
    G --> PA[pip-audit<br/>requirements.txt]
    SEC1 --> ST[style<br/>pylint 88]
    PA --> ST
    ST --> UN[unit<br/>pytest + BDD, 80 %] --> E2E[e2e<br/>Playwright, fake] --> DK[docker<br/>docker build]
    DK -- "checksPass" --> RD["Render<br/>render.yaml, ENVIRONMENT=production<br/>MULTI_AGENT=true, INJECTION_MODE=block"]
    RD -- "compliance al arrancar" --> LIVE[Servicio vivo]
    LIVE -- "MODEL_PROVIDER=gateway" --> CF[(Cloudflare AI Gateway<br/>Workers AI)]
    LIVE -. "LANGSMITH_TRACING=true<br/>HIDE_INPUTS y HIDE_OUTPUTS" .-> LS[(LangSmith)]
    LIVE --> SM["scripts/smoke.py y<br/>scripts/load_test.py"]
```

En local, `docker compose up` levanta el mismo contenedor con `MODEL_PROVIDER=fake`. Los secretos (`API_KEYS`,
`CF_ACCOUNT_ID` y `CF_API_TOKEN`) se escriben solo en Render, con `sync: false`; `LANGSMITH_API_KEY` y la clave
`monitor:<clave>:metrics` se agregan en Render > Environment. El detalle de amenazas y permisos está en
`doc/security.md`; los eventos y métricas, en `doc/observability.md`; las palancas de costo, en
`doc/cost-report.md`.

## Decisiones

- [0001 API sin estado](adr/0001-stateless-api.md)
- [0002 Interfaz de modelo](adr/0002-model-interface.md)
- [0003 Bucle con tope](adr/0003-bounded-agent-loop.md)
- [0004 Id por petición y log JSON](adr/0004-request-id-and-json-logs.md)
- [0005 Métricas en memoria por proceso](adr/0005-per-process-metrics.md)
- [0006 Trazas de LangSmith opcionales](adr/0006-optional-langsmith-tracing.md)
- [0007 Enrutamiento por regla; modelos por papel y agentes por petición](adr/0007-rule-based-routing.md)
  (modificado por 0013 y 0015)
- [0008 `Completion` y costo fuera del agente](adr/0008-completion-and-cost.md)
- [0009 Modelo real por AI Gateway](adr/0009-gateway-model.md)
- [0010 Clave por cliente y límite en un middleware que falla cerrado](adr/0010-api-keys-and-rate-limit.md)
- [0011 Compliance como código](adr/0011-compliance-as-code.md)
- [0012 Contenedor, CI en seis trabajos y Render](adr/0012-container-ci-and-render.md) (modificado por 0016)
- [0013 Supervisor y especialistas con mínimo privilegio](adr/0013-supervisor-and-specialists.md)
- [0014 Revisor determinista](adr/0014-deterministic-reviewer.md)
- [0015 Reintentos y modelo de respaldo](adr/0015-retries-and-model-fallback.md)
- [0016 PII, guardrails y scopes](adr/0016-pii-guardrails-and-scopes.md)
- [0017 Caché de respuestas en el proceso](adr/0017-answer-cache.md)
