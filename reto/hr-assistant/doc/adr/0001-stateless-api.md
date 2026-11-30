# 0001. API sin estado con historial en el cliente

Estado: propuesto

## Contexto

El HR Assistant debe escalar corriendo más copias del proceso. Si el servidor guardara conversaciones en
memoria, cada copia tendría un historial distinto y haría falta afinidad de sesión o un almacén compartido.

## Decisión

La API no guarda nada entre peticiones. El navegador conserva el historial y lo envía en el campo opcional
`history` de `POST /ask`. Las dependencias (configuración, modelo, directorio) se crean al arrancar, son de solo
lectura y se inyectan en `create_app()`. `GET /health` expone el `pid` para comprobar qué copia respondió.

## Consecuencias

- Escalar es lanzar más procesos detrás de un balanceador, sin coordinación.
- Cada petición viaja con todo su historial: más bytes y más tokens de entrada a medida que crece la conversación.
- El cliente puede manipular el historial; es aceptable porque los datos son de solo lectura.
- El tamaño de `history` está acotado: `/ask` responde `422` si trae más de `MAX_HISTORY_MESSAGES` mensajes (por
  omisión 100) o si algún `content` pasa de `MAX_MESSAGE_CHARS` caracteres (por omisión 4000). Al modelo solo
  llegan los últimos `HISTORY_WINDOW` mensajes (ADR 0007).
