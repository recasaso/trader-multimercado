---
name: trader-ticket
description: >-
  Ticket de orden para cargar a mano. Reemplaza al ejecutor de órdenes del
  original: este paquete no se conecta a ningún broker ni exchange. Muestra cada
  orden que pasó trader-risk como un ticket en palabras simples (compra,
  cantidad, tipo, stop-loss, take-profit, pérdida máxima y costo, en USD),
  registra lo que el usuario cargó o descartó, sus ejecuciones reales y arma el
  ticket de venta para cerrar. Usar cuando el usuario diga "mostrame la orden",
  "cómo la cargo", "ya la cargué", "me ejecutó a", "cerrá la posición", "salir",
  "diario de trades", o después de /trader-risk.
---

# trader-ticket

El último paso es del usuario: él carga la orden en su broker o exchange, si quiere. Esta skill prepara el ticket y lleva el registro.

`${CLAUDE_SKILL_DIR}` es la carpeta de esta skill. Todo se guarda en la carpeta `trader/` del proyecto (o en `TRADER_DIR`), y cada skill lee lo que escribió la anterior.

```bash
python3 "${CLAUDE_SKILL_DIR}/ticket.py" show                                   # LISTO, NO LISTO o BLOQUEADO
python3 "${CLAUDE_SKILL_DIR}/ticket.py" log --index 1 --status cargada --reply "la cargué"
python3 "${CLAUDE_SKILL_DIR}/ticket.py" log --index 1 --status descartada
python3 "${CLAUDE_SKILL_DIR}/ticket.py" fill --symbol GGALD.BA --side buy --qty 80 --price 3.30
python3 "${CLAUDE_SKILL_DIR}/ticket.py" close --symbol GGALD.BA                # venta por lo que tenés
python3 "${CLAUDE_SKILL_DIR}/ticket.py" journal
```

## Qué lee y escribe

| archivo | qué |
| --- | --- |
| `trader/orders.json` | las órdenes propuestas (trader-budget o `close`) |
| `trader/state/risk.json` | veredictos de hoy; solo un PASS de hoy es LISTO |
| `trader/state/journal.json` | cada ticket cargado o descartado y cada ejecución; trader-risk lo usa para los límites del día |
| `trader/portfolio.json` | efectivo y posiciones en USD, actualizado por `fill` |

## Pasos

1. `show`. Mostrá un ticket por vez. Si no está LISTO, vuelve a `/trader-risk`.
2. Explicá cómo cargarlo: compra, stop y objetivo como OCO o bracket si la plataforma lo tiene; si no, alertas con `/trader-alerts`.
3. Cuando el usuario diga que lo cargó o lo descartó, `log` con sus palabras textuales en `--reply`.
4. Cuando informe precio y cantidad ejecutados, `fill`. Al cerrar, `close`, después `/trader-risk`, y el usuario carga la venta.

## Lo que nunca hace

No se conecta a brokers ni exchanges, no pide ni guarda claves, no envía órdenes, no promete precios de ejecución y no opera desde tareas programadas.

## Reglas que no cambian

- Herramienta de investigación y educación, no asesoramiento financiero. Un PASS es un control de reglas, no una recomendación.
- Nada en este paquete ejecuta operaciones, se conecta a un broker o exchange, ni pide claves, contraseñas o API keys. Si el usuario pega una clave, pedile que borre el mensaje y la regenere.
- Los tickets se cargan a mano, por el usuario, en su propia plataforma.
- Nunca inventes cifras: si falta un dato, decí "sin dato". Separá hechos (con fuente y fecha), estimaciones y suposiciones.
- Sin corto, margen ni apalancamiento (futuros) salvo que el config lo permita y el usuario lo confirme.
- Todo se expresa solo en dólares (USD).
- Los datos gratuitos (Yahoo, Binance, Google News) son no oficiales y con demora.
