---
name: trader-budget
description: >-
  Administrador de presupuesto multimercado. Dimensiona la posición según tu
  presupuesto y tu pérdida máxima por trade, siempre en dólares, respetando el
  lote de cada mercado (acciones enteras, lotes de 100 en Tokio, micro lotes en
  forex, fracciones en cripto) y el multiplicador de los futuros. Incluye
  comisiones estimadas, dice qué límite manda y escribe UN ticket propuesto en
  trader/orders.json. Usar cuando el usuario diga "cuántas compro", "tamaño de
  la posición", "cuánto invierto", "tengo X dólares", "quiero arriesgar X por
  trade", "position size", o después de /trader-exit.
---

# trader-budget

El stop decide el tamaño: cuanto más lejos el stop, menos unidades. Escribe una propuesta; no se envía nada.

`${CLAUDE_SKILL_DIR}` es la carpeta de esta skill. Todo se guarda en la carpeta `trader/` del proyecto (o en `TRADER_DIR`), y cada skill lee lo que escribió la anterior.

```bash
python3 "${CLAUDE_SKILL_DIR}/size.py"                  # trader/plan.json + trader/config.json
python3 "${CLAUDE_SKILL_DIR}/size.py" --write          # -> trader/orders.json
python3 "${CLAUDE_SKILL_DIR}/size.py" --limit --write  # límite al precio de entrada del plan
python3 "${CLAUDE_SKILL_DIR}/size.py" --limit 5300 --json
```

## Paso 1: las reglas, una sola vez

Si no existe `trader/config.json`, copiá `config.example.json` de esta carpeta y preguntá cada valor en palabras simples:

- Todos los montos están en USD.
- **budget**, **cash_buffer_pct** (10), **max_loss_per_trade** (50), **max_position_pct** (25), **max_order**, **min_order**.
- **fees_pct**: costo por lado de tu broker o exchange (comisión + derechos + IVA). Por defecto 0: poné el real.
- Límites del día para trader-risk: **max_daily_loss**, **max_trades_per_day**, **min_reward_risk**, **require_stop**, ventana `no_entries_before/after` y `flat_by` (null = valores del mercado).
- **markets_allowed** (vacío = todos), **max_crypto_pct** (20), **blocked**, **allow_short/margin/leverage** (false).
- **fx.manual** solo si querés fijar un tipo de cambio de conversión, y **multipliers** (futuros fuera de ES, NQ, YM, RTY, MES, MNQ, CL, GC, SI).

## Paso 2: el tamaño

La cantidad es la menor de: pérdida máxima / riesgo por unidad (con comisiones), tope de posición, orden máxima, efectivo menos el colchón y, en cripto, el tope cripto. Se redondea hacia abajo al lote. Si ni una unidad entra, es un NO con el motivo; no achica la regla.

- Los precios ya llegan en USD (especie D en BYMA, conversión en otros mercados).
- Un precio fresco de `trader/prices.json` mayor que la entrada del plan aumenta el riesgo medido.
- Futuros: costo y riesgo x multiplicador del contrato; sin multiplicador conocido no dimensiona.

## Pasos

1. Config listo, plan de hoy listo.
2. `size.py --write` y leé: cantidad, costo en USD, pérdida máxima y qué límite manda.
3. Siguiente: `/trader-risk`. Después `/trader-ticket`.

## Reglas que no cambian

- Herramienta de investigación y educación, no asesoramiento financiero. Un PASS es un control de reglas, no una recomendación.
- Nada en este paquete ejecuta operaciones, se conecta a un broker o exchange, ni pide claves, contraseñas o API keys. Si el usuario pega una clave, pedile que borre el mensaje y la regenere.
- Los tickets se cargan a mano, por el usuario, en su propia plataforma.
- Nunca inventes cifras: si falta un dato, decí "sin dato". Separá hechos (con fuente y fecha), estimaciones y suposiciones.
- Sin corto, margen ni apalancamiento (futuros) salvo que el config lo permita y el usuario lo confirme.
- Todo se expresa solo en dólares (USD).
- Los datos gratuitos (Yahoo, Binance, Google News) son no oficiales y con demora.
