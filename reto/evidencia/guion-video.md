# Guion del video (5 minutos como máximo)

Lo graba la persona. Cada bloque dice qué mostrar en pantalla y qué decir. Las cifras salen de los archivos de
esta carpeta; si cambian, hay que corregirlas aquí. Los tiempos son acumulados.

Antes de grabar:
- Abrir en pestañas: el PR del fork, `reto/README.md` en GitHub, la página <https://hr-assistant-is2j.onrender.com>,
  LangSmith (proyecto del producto) y las capturas de [capturas/](capturas/README.md).
- Cerrar todo lo que muestre el correo, el `account_id` de Cloudflare o valores de variables de Render.
- Si se teclea una clave en la terminal, que sea con `read -s` y fuera de cuadro. Ninguna clave en pantalla.

## 0:00 – 0:30 · El problema y el resultado

**Pantalla:** `reto/README.md` en GitHub, primer párrafo y la tabla de pasos.

**Decir:**
> El HR Assistant de la sesión 4 ya estaba en producción, pero era un solo agente. En este reto, una fábrica de
> agentes lo convirtió en un sistema multi-agente: un supervisor, dos especialistas con mínimo privilegio y un
> revisor. Además, le agregó seguridad, costos y observabilidad por agente. Yo no programé el producto: aprobé el
> plan, aprobé la publicación y revisé la evidencia.

## 0:30 – 1:30 · La fábrica y sus compuertas

**Pantalla:** [pipeline.md](pipeline.md), después la carpeta [gates/](gates/) y la primera línea de
[qa-review.md](qa-review.md).

**Decir:**
> La especificación es `spec/05-reto.md`, y cada punto tiene un agente dueño. El flujo empieza con el arquitecto,
> sigue con mi aprobación y con qa-unit, que escribe primero las pruebas en rojo. Después vienen developer y costs,
> y luego security, deploy y qa-e2e en paralelo. Al final van observability y las compuertas.
> No es el agente quien decide si terminó: lo decide el código. Las compuertas unit (cobertura de 80 % o más),
> contract, qa, e2e, evaluate y load dieron cero, y qa-style aprobó contra QA.md. Un hook impide que cualquier agente
> publique sin mi aprobación.

## 1:30 – 2:45 · Multi-agente en producción

**Pantalla:** la página en Render. Preguntar «Compara a EMP-0002 con el resto del departamento de Tecnologia» y
señalar los agentes que muestra la respuesta. Después [capturas/langsmith-arbol-paralelo.png](capturas/langsmith-arbol-paralelo.png)
y [capturas/langsmith-supervisor-llm.png](capturas/langsmith-supervisor-llm.png).

**Decir:**
> El supervisor primero decide por regla. Si hay un id de empleado, va al especialista de empleados; si hay un
> departamento, al de departamentos; si hay los dos, los corre en paralelo. Solo cuando la pregunta es ambigua le
> pregunta al modelo.
> En LangSmith se ve el árbol: ask, supervisor, los dos especialistas solapados en el tiempo y el revisor. Cada
> especialista solo tiene su herramienta.
> La pregunta «¿quién tiene más antigüedad?» no tiene id ni departamento, así que la clasificó el modelo en
> 0.21 segundos.
> El revisor es determinista: no gasta tokens y tarda menos de un milisegundo.

## 2:45 – 3:30 · Seguridad

**Pantalla:** [capturas/render-logs-pii-detected.png](capturas/render-logs-pii-detected.png), y luego la tabla
«Resumen» de [produccion-preguntas.md](produccion-preguntas.md) (pregunta 5) y su última línea
(`metrics con monitor: 200`, `metrics con smoke: 403`).

**Decir:**
> El producto detecta PII mexicana: correo, teléfono, CURP, RFC, NSS, tarjeta y CLABE. Lo hace antes de llamar al
> modelo y otra vez en la respuesta. En producción, el correo de la pregunta 5 no aparece en la respuesta, y el
> evento de auditoría registra el tipo y la cantidad, nunca el valor.
> Cada cliente tiene scopes: con la clave de monitoreo, /metrics da 200; con la de la prueba de humo, da 403.
> También hay un guardrail de inyección en modo block, se quitan los caracteres de control y gitleaks corre en el CI.

## 3:30 – 4:20 · Costos y carga

**Pantalla:** [cost-report.md](cost-report.md), primero la tabla simulada y luego la de costo por agente.
Después [load-test.md](load-test.md), la tabla de Render.

**Decir:**
> Contra la línea base de un solo agente, la configuración optimizada cuesta 89.7 % menos con la misma calidad. Eso
> sale de la ventana de historial, de la caché de respuestas, del despacho por regla y de un prompt corto por
> especialista.
> En producción, el supervisor gastó 0.000007 dólares en seis preguntas: solo la ambigua llamó al modelo. La
> pregunta repetida salió de la caché con costo cero, en 0.20 segundos en vez de 1.87.
> En la prueba de carga contra Render hubo 50 peticiones, cero 5xx y un p95 de 1.78 segundos. Los 429 son
> esperados, porque el límite por cliente funciona.

## 4:20 – 5:00 · Lo que no salió bien y el cierre

**Pantalla:** [capturas/hr-assistant-website-agentes.png](capturas/hr-assistant-website-agentes.png) y la
sección «Hallazgos» de [produccion-preguntas.md](produccion-preguntas.md#hallazgos). Cerrar en el PR.

**Decir:**
> Un hallazgo real: en la página, con historial, el modelo respondió dos veces sin llamar a herramientas e inventó
> datos de EMP-0001. El revisor no lo detectó, porque la regla de la especificación acepta un id que aparezca en
> la pregunta. El producto cumple la spec; el hueco está en la regla. Queda como riesgo abierto, con la corrección
> propuesta: exigir que haya una salida de herramienta para cada id citado.
> Todo está en el PR: el commit de la fase 5 muestra solo lo que cambió la fábrica en hr-assistant, y cada cifra
> de este video está en la carpeta evidencia.
