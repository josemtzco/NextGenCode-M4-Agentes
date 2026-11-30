# Arquitectura del HR Assistant

Asistente de Recursos Humanos que responde preguntas sobre empleados. Es una API FastAPI sin estado, con un solo
agente en un bucle con tope. El modelo está detrás de una interfaz y los datos son de solo lectura, en
`data/employees.json`.

- Desde la sesión 2 cada petición lleva un `request_id`, deja un log JSON por evento, alimenta `GET /metrics` y,
  si se enciende, deja trazas en LangSmith.
- Desde la sesión 3 hay un modelo real (Workers AI por AI Gateway, `MODEL_PROVIDER=gateway`) y cuatro palancas
  de costo: enrutamiento por regla, ventana de historial, tope de salida y caché del gateway. Cada respuesta dice
  qué modelo usó y cuánto costó.
- Desde la sesión 4, `/ask` y `/metrics` piden una clave por cliente (`X-API-Key`) y tienen un límite de
  peticiones por minuto. Con `ENVIRONMENT=production`, el producto se niega a arrancar si rompe una regla de
  compliance. Se empaqueta en un contenedor y Render lo publica solo si pasa el CI.

## Componentes

```mermaid
flowchart LR
    U[Personal de RH] --> W["Página web<br/>static/index.html<br/>(clave en sessionStorage,<br/>historial y request_id)"]
    W -- "POST /ask + X-API-Key" --> MW
    H[Monitor] -- "GET /health (libre)<br/>GET /metrics + X-API-Key" --> MW
    subgraph API["main.py create_app()"]
        MW["Middleware de observabilidad<br/>X-Request-ID, evento request<br/>con client, error 500"] --> AC["Middleware de acceso<br/>solo /ask y /metrics<br/>401 sin clave, 429 + Retry-After"]
        AC --> R["Rutas /, /health, /docs, /ask, /metrics<br/>502 si el modelo falla"]
    end
    SE["security.py<br/>ApiKeys (compare_digest)<br/>RateLimiter (ventana 60 s)"] --> AC
    C["config.py<br/>variables validadas<br/>(claves y tokens con repr=False)"] --> API
    CP["compliance.py<br/>reglas de producción"] --> C
    R -- "route(question)" --> RT["router.py<br/>regla: small o large + motivo"]
    R -- "window(history)" --> CO["costs.py<br/>ventana y PriceTable"]
    P[("data/model_prices.json")] --> CO
    R --> AG["agent.py<br/>uno por modelo"]
    AG -- "complete(messages) -> Completion" --> L["llm.py<br/>FakeModel(name) o GatewayModel"]
    L -. "solo con gateway" .-> GW[(Cloudflare AI Gateway<br/>Workers AI)]
    AG -- "herramientas" --> D["directory.py<br/>solo lectura"]
    D --> J[("data/employees.json")]
    R --> O["observability.py<br/>Clock, JsonLogger, Metrics"]
    MW --> O
    O --> S[("stdout<br/>una línea JSON por evento")]
    O -- "Clock" --> SE
    T["tracing.py<br/>metadatos request_id y client"] -. "envuelve agentes, modelos y herramientas" .-> AG
    T -. "solo si LANGSMITH_TRACING y clave" .-> LS[(LangSmith)]
```

## Vida de una petición

```mermaid
sequenceDiagram
    participant W as Página web
    participant MW as Observabilidad
    participant AC as Acceso
    participant API as /ask
    participant AG as agent.py
    participant OB as observability.py
    W->>MW: POST /ask (X-API-Key, X-Request-ID opcional)
    MW->>MW: request_id = encabezado o UUID4; inicio = clock
    MW->>AC: petición
    alt clave ausente o inválida
        AC-->>MW: 401 {"detail": "invalid or missing API key"}
    else el cliente pasó RATE_LIMIT_PER_MINUTE
        AC-->>MW: 429 {"detail": "rate limit exceeded"} + Retry-After
    else clave válida y con cupo
        AC->>API: request.state.client
        API->>API: límites (422), route, window
        API->>AG: run(...) dentro de tracer.context(request_id, client)
        AG->>OB: audit {client, tool, args}
        AG-->>API: AgentResult
        API->>OB: agent_run {client, conteos, model, route, cost_usd}
        API-->>MW: {answer, ..., request_id, model, route, cached_calls, cost_usd}
    end
    MW->>OB: request {client, method, path, status, latency_ms} y Metrics
    MW-->>W: respuesta con X-Request-ID
    Note over W: 401 se muestra como «Clave inválida»; 429, como «Demasiadas preguntas; espera N segundos»
```

## Entrega

```mermaid
flowchart LR
    G[Push o pull request en GitHub] --> S1[style<br/>pylint 88] --> S2[unit<br/>pytest + BDD, 80 %] --> S3[e2e<br/>Playwright, fake] --> S4[docker<br/>docker build]
    S4 -- "checksPass" --> RD["Render (Blueprint render.yaml)<br/>ENVIRONMENT=production, gateway"]
    RD -- "compliance al arrancar" --> LIVE[Servicio vivo]
    LIVE --> SM["scripts/smoke.py<br/>/health 200, /ask 401 y 200"]
```

Los secretos (`API_KEYS`, `CF_ACCOUNT_ID` y `CF_API_TOKEN`) se escriben solo en Render, con `sync: false`. Los
opcionales (`CF_AIG_TOKEN` y `LANGSMITH_API_KEY`) se agregan en Render > Environment si se usan. Las reglas de
producción y dónde se comprueban están en [compliance-checklist.md](compliance-checklist.md).

## Decisiones

- [0001 API sin estado](adr/0001-stateless-api.md)
- [0002 Interfaz de modelo](adr/0002-model-interface.md)
- [0003 Bucle con tope](adr/0003-bounded-agent-loop.md)
- [0004 Id por petición y log JSON](adr/0004-request-id-and-json-logs.md)
- [0005 Métricas en memoria por proceso](adr/0005-per-process-metrics.md)
- [0006 Trazas de LangSmith opcionales](adr/0006-optional-langsmith-tracing.md)
- [0007 Enrutamiento por regla, un agente por modelo](adr/0007-rule-based-routing.md)
- [0008 `Completion` y costo fuera del agente](adr/0008-completion-and-cost.md)
- [0009 Modelo real por AI Gateway](adr/0009-gateway-model.md)
- [0010 Clave por cliente y límite en un middleware que falla cerrado](adr/0010-api-keys-and-rate-limit.md)
- [0011 Compliance como código](adr/0011-compliance-as-code.md)
- [0012 Contenedor, CI en cuatro etapas y Render](adr/0012-container-ci-and-render.md)
