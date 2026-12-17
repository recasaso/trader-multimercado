---
name: trader-pelosi
description: >-
  Seguimiento de operaciones declaradas por congresistas de EE.UU. (STOCK Act):
  lee los reportes PTR del House Clerk apenas se publican, avisa una vez por
  reporte nuevo y convierte cada PDF en filas (quién, titular, acción, compra o
  venta, opciones, fecha, rango de monto, días de demora). Marca operaciones en
  activos que tenés. Solo EE.UU. (sirve también para el subyacente de un
  CEDEAR). Usar cuando el usuario diga "qué compra Pelosi", "operaciones del
  Congreso", "congressional trades", "Pelosi tracker".
---

# trader-pelosi

Herramienta del paquete original, sin cambios (`ptr.py`, MIT). Solo cubre la Cámara de Representantes de EE.UU. Es rápida, no anticipada: un PTR se presenta hasta 45 días después de la operación. Son datos públicos, no información privilegiada; decilo siempre.

`${CLAUDE_SKILL_DIR}` es la carpeta de esta skill. Todo se guarda en la carpeta `trader/` del proyecto (o en `TRADER_DIR`), y cada skill lee lo que escribió la anterior.

```bash
python3 "${CLAUDE_SKILL_DIR}/ptr.py" index --member pelosi          # sus PTR de este año
python3 "${CLAUDE_SKILL_DIR}/ptr.py" new --read                     # reportes nuevos desde el último control
python3 "${CLAUDE_SKILL_DIR}/ptr.py" fetch 20035590                 # un PTR, leído
python3 "${CLAUDE_SKILL_DIR}/ptr.py" new --read --tickers NVDA AAPL # marca operaciones en esos tickers
```

Lee `disclosures-clerk.house.gov` (índice anual y PDFs). Para leer los PDF localmente usa `pdftotext` (poppler) si está instalado. Escribe `trader/state/pelosi.json` y guarda los PDF en `trader/state/ptr-pdfs/`.

## Reglas

- Citá el reporte (DocID y link), no un sitio de terceros.
- Los montos son rangos ("US$ 1.000.001 - 5.000.000"), nunca un número.
- SP = cónyuge, JT = conjunta, DC = hijo dependiente.
- Mostrá la demora entre operación y presentación; más de 45 días es tarde.
- Una opción no es una compra de acciones.

## Reglas que no cambian

- Herramienta de investigación y educación, no asesoramiento financiero. Un PASS es un control de reglas, no una recomendación.
- Nada en este paquete ejecuta operaciones, se conecta a un broker o exchange, ni pide claves, contraseñas o API keys. Si el usuario pega una clave, pedile que borre el mensaje y la regenere.
- Los tickets se cargan a mano, por el usuario, en su propia plataforma.
- Nunca inventes cifras: si falta un dato, decí "sin dato". Separá hechos (con fuente y fecha), estimaciones y suposiciones.
- Sin corto, margen ni apalancamiento (futuros) salvo que el config lo permita y el usuario lo confirme.
- Todo se expresa solo en dólares (USD).
- Los datos gratuitos (Yahoo, Binance, Google News) son no oficiales y con demora.
