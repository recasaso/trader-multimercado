---
name: trader-risk
description: >-
  Gestor de riesgo multimercado. Controla cada orden propuesta contra tus
  límites y frena lo que se pasa: stop obligatorio, pérdida en el stop contra tu
  máximo por trade, reward:risk mínimo, pérdida diaria acumulada, trades por
  día, ventana horaria y mercado abierto (intradía), mercados permitidos, lista
  bloqueada, tamaño, tope por posición y por cripto, colchón de efectivo, corto,
  margen y apalancamiento (futuros), duplicados. Salir nunca se bloquea por un
  límite diario. Imprime PASS o BLOCK con el motivo. Usar cuando el usuario diga
  "controlá la orden", "es seguro", "rompe mis reglas", "puedo tomar este
  trade", "risk check", o antes de /trader-ticket, siempre.
---

# trader-risk

Es la puerta entre una propuesta y el ticket. Un BLOCK es final para esa orden.

`${CLAUDE_SKILL_DIR}` es la carpeta de esta skill. Todo se guarda en la carpeta `trader/` del proyecto (o en `TRADER_DIR`), y cada skill lee lo que escribió la anterior.

```bash
python3 "${CLAUDE_SKILL_DIR}/check.py"            # trader/orders.json -> trader/state/risk.json
python3 "${CLAUDE_SKILL_DIR}/check.py" --json
python3 "${CLAUDE_SKILL_DIR}/check.py" --no-write
```

## Entradas y salidas

Una **salida** (venta que solo reduce lo que tenés) se controla en formato, corto y apalancamiento. Todo lo demás aplica a **entradas**.

## Los controles

| control | bloquea cuando |
| --- | --- |
| formato | falta símbolo, lado, cantidad, tipo o precio límite |
| corto / apalancamiento | venta de más de lo que tenés; futuro con `allow_leverage` false |
| mercado / bloqueado | fuera de `markets_allowed`, o en `blocked` |
| stop | sin stop con `require_stop`; stop en o sobre la entrada |
| pérdida | cantidad x (entrada - stop) + comisiones, convertida, supera `max_loss_per_trade` |
| reward:risk | bajo `min_reward_risk` |
| pérdida diaria / trades / órdenes | lo cargado hoy (diario de trader-ticket) más esta supera el límite |
| tamaño / posición / cripto | bajo el mínimo, sobre la orden máxima, posición o total cripto sobre su tope |
| efectivo | deja menos del colchón, o necesitaría margen |
| moneda | la orden no está en USD |
| ventana | intradía con el mercado cerrado o fuera de la ventana horaria local |
| duplicada | misma compra dos veces en el lote o ya cargada hoy |

- Mide la pérdida desde el mayor entre la entrada del plan y un precio fresco (menos de 15 min) de `trader/prices.json`.
- "Hoy" es el día local de la computadora (`day_offset_hours` en el config para fijarlo).
- Una orden que no esté en USD se bloquea: rehacé el plan.
- Avisos que no bloquean: swing con mercado cerrado, forex y apalancamiento, plan intradía de otro día.

## Pasos

1. Corré `check.py` después de `/trader-budget` o de un `close`.
2. Decí PASS o BLOCK de cada orden con los motivos y los avisos.
3. Un BLOCK vuelve al plan o al tamaño; nunca lo saltees ni cambies el config sin que el usuario lo pida.

## Reglas que no cambian

- Herramienta de investigación y educación, no asesoramiento financiero. Un PASS es un control de reglas, no una recomendación.
- Nada en este paquete ejecuta operaciones, se conecta a un broker o exchange, ni pide claves, contraseñas o API keys. Si el usuario pega una clave, pedile que borre el mensaje y la regenere.
- Los tickets se cargan a mano, por el usuario, en su propia plataforma.
- Nunca inventes cifras: si falta un dato, decí "sin dato". Separá hechos (con fuente y fecha), estimaciones y suposiciones.
- Sin corto, margen ni apalancamiento (futuros) salvo que el config lo permita y el usuario lo confirme.
- Todo se expresa solo en dólares (USD).
- Los datos gratuitos (Yahoo, Binance, Google News) son no oficiales y con demora.
