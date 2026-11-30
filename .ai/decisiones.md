# Decisiones

## 2026-11-29 · Sesión 3: soporte de gateway autenticado (`CF_AIG_TOKEN`)

- **Decisión:** agregar a `spec/03-costs.md` la variable opcional y secreta `CF_AIG_TOKEN`. Si tiene valor, cada
  llamada al AI Gateway lleva `cf-aig-authorization: Bearer {CF_AIG_TOKEN}`. Si está vacía, el comportamiento no
  cambia.
- **Por qué:** los gateways nuevos de Cloudflare exigen autenticación y no permiten apagarla. Sin ese encabezado, el
  gateway responde `401 AiGatewayError 2009 Unauthorized` y el producto devuelve 502. Se probó a mano con los dos
  encabezados y respondió 200.
- **Alternativas:**
  - Apagar Authenticated Gateway: Cloudflare ya no lo permite.
  - Llamar a Workers AI directo, sin gateway: se pierden la caché y los logs del gateway, y contradice la spec.
  - Reusar `CF_API_TOKEN` en los dos encabezados: son tokens distintos.
- **Quién la implementa:** `qa-unit` escribe las pruebas, `costs` hace el cambio, y después se corren las cinco
  verificaciones.
