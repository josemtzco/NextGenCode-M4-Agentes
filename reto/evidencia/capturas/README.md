# Capturas

Las tomó la persona el 2026-11-30 en producción, después de las preguntas de
[../produccion-preguntas.md](../produccion-preguntas.md). Están recortadas: sin correo, sin `account_id` y con los
valores de Environment ocultos.

| Captura | Qué muestra | Requisito (`spec/05-reto.md`) |
| --- | --- | --- |
| [langsmith-arbol-paralelo.png](langsmith-arbol-paralelo.png) | Traza de la pregunta 3 (`request_id` `e0490ee3…`): `ask` → `supervisor` → `employee_agent` y `department_agent` solapados en el tiempo → `llm`/`tool` → `reviewer`. Metadatos `agent`, `client`, `cost_usd` y `request_id`, y el commit `47d840f` en `RENDER_GIT_COMMIT` | 1 (paralelo) y 4.1 (árbol de trazas) |
| [langsmith-supervisor-llm.png](langsmith-supervisor-llm.png) | Traza de la pregunta 4 (`8754948b…`): el `supervisor` hace una llamada `llm` de 0.21 s para clasificar y delega en `employee_agent` | 1.3 (LLM solo si la pregunta es ambigua) |
| [langsmith-metadata.png](langsmith-metadata.png) | Traza de la pregunta 6 (`0d0538c9…`), que salió de la caché: `ask` en 0.00 s, `cost_usd` 0, sin hijos | 3.3 (caché de respuestas) y 4.1 |
| [langsmith-lista.png](langsmith-lista.png) | Lista de corridas: `ask`, `supervisor`, especialistas, `llm`, herramientas y `reviewer`, con su latencia | 4.1 |
| [cloudflare-gateway-logs.png](cloudflare-gateway-logs.png) | Logs del AI Gateway: llamadas a llama-3.1-8b y llama-3.3-70b, con tokens, costo y duración | 3 (costo real y ruteo chico/grande) |
| [cloudflare-gateway-analytics.png](cloudflare-gateway-analytics.png) | Analytics del gateway: 86 peticiones, 19.8k tokens, 0 errores y tokens por modelo | 3 |
| [render-live.png](render-live.png) | El servicio `hr-assistant` en *Live*, desplegado de `josemtzco/hr-assistant` en `47d840f` y con Blueprint | 5 (despliegue) |
| [render-deploy.png](render-deploy.png) | El despliegue después de cambiar `API_KEYS` (`Environment updated`), con el log de arranque | 5 |
| [render-environment.png](render-environment.png) | Los nombres de las variables de producción (`API_KEYS`, `PII_MODE`, `INJECTION_MODE`, `ANSWER_CACHE_*`, `MULTI_AGENT`, `LANGSMITH_*`…), con los valores ocultos | 2 (secretos fuera del código) y 5.4 |
| [render-logs-agentes.png](render-logs-agentes.png) | Logs filtrados por `delegation`: eventos `audit` por agente y cliente; la pregunta 3 delega en los dos especialistas en el mismo milisegundo | 2.5 (auditoría) y 1 (paralelo) |
| [render-logs-pii-detected.png](render-logs-pii-detected.png) | Eventos `audit` con `action: "pii_detected"`, `types: ["email"]` y `count`, **sin** el valor. También `startup` con `pii_mode: "redact"` e `injection_mode: "block"` | 2.1 (PII) y 2.5 |
| [github-actions-ci.png](github-actions-ci.png) | CI de `47d840f` en verde: `secrets` y `pip-audit` en paralelo primero, luego `style` → `unit` → `e2e` → `docker`. gitleaks: «No leaks detected» | 5.3 (CI) |
| [hr-assistant-website-agentes.png](hr-assistant-website-agentes.png) | La página muestra los agentes de cada respuesta. **También muestra un hallazgo:** dos respuestas con datos inventados (ver abajo) | 1.9 (la página muestra los agentes) |

## Hallazgo visible en `hr-assistant-website-agentes.png`

En una conversación con historial, dos respuestas salieron **sin llamar a ninguna herramienta** («Herramientas
usadas: ninguna») y con datos que no existen:

- EMP-0001 aparece como «Ana Gómez, Gerente de Recursos Humanos, desde 2018». En los datos es Ana López,
  Analista de datos, desde 2019.
- EMP-0003 aparece en «el área de Desarrollo de Software», un área que no existe en los datos.

El revisor no lo detecta porque la regla de la spec (`spec/05-reto.md`, punto 1.4) acepta un `EMP-xxxx` que
aparezca **en la pregunta**, aunque ninguna herramienta lo haya devuelto. El producto cumple la spec; el hueco está
en la regla. Detalle en [../produccion-preguntas.md](../produccion-preguntas.md#hallazgos).
