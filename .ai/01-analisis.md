# Análisis

## Stack (existente o propuesto) y por qué
- Producto: Python 3.12, FastAPI, httpx, langsmith, pytest/pytest-bdd, Playwright, Docker, GitHub Actions y Render
  (plan free). Es lo que ya está en producción; el reto lo evoluciona, no lo reescribe.
- Modelos: Cloudflare Workers AI por AI Gateway (Llama 3.1 8B y 3.3 70B). Se mantiene por el presupuesto (cuota
  gratis).
- Multi-agente: clases propias sobre el `Agent` existente (bucle con tope), concurrencia con
  `ThreadPoolExecutor`. Sin LangGraph ni CrewAI: no hace falta una dependencia nueva para un grafo de 4 nodos, y
  las pruebas siguen sin red.
- Fábrica: Claude Code con agentes, hooks y verificación por código (`reto/`, copiada de `sesion04/`).

## Alternativas consideradas
- LangGraph para orquestar: agrega una dependencia y una curva de aprendizaje, y el trazado ya existe con
  `tracer.wrap`.
- Rastrear `product/` directo en el fork: tiene su propio `.git` (repo privado `hr-assistant`), y git lo trataría
  como un repo anidado.
- Implementar a mano con `/fase`: más rápido, pero la persona eligió la fábrica.

## Riesgos
- La cuota de Claude Pro se agota durante `/factory`: topes de 2 correcciones y escalar a la persona.
- Render free duerme el servicio: las pruebas esperan hasta 90 s.
- El modelo pequeño no respeta el JSON del protocolo: el revisor y el mensaje seguro lo cubren, y triage atiende
  lo demás.
- Conflictos si dos agentes editan `main.py` a la vez: developer, costs y observability van en secuencia.

## Incógnitas / cosas a validar pronto
- Si la cuota gratis de Workers AI alcanza para la corrida real de costos (línea base + optimizada) y la carga
  contra Render.
- Si el token de Cloudflare actual tiene solo los permisos mínimos (AI Gateway / Workers AI), para documentarlo
  en la matriz de mínimo privilegio.
