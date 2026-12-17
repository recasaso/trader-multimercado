---
name: trader-entry
description: >-
  Gatillo de entrada multimercado. Mira un setup vela por vela y dice el momento
  de entrar: rango de apertura de la sesión (o desde una hora UTC en cripto y
  forex), un nivel que le des, o la ruptura del máximo de N velas en cualquier
  temporalidad (5m, 15m, 1h, diaria). Solo cuenta velas CERRADAS. Dice esperando
  y a qué distancia, disparó con hora y precio, venció o mercado cerrado, y
  escribe trader/entry.json. Solo largos. Usar cuando el usuario diga "avisame
  cuándo entrar", "vigilá GGAL", "rompió?", "entry signal", "time my entry", o
  después del escáner.
---

# trader-entry

Convierte un setup en un momento: la vela que lo confirma. Una mecha sobre el nivel no es una entrada; un CIERRE sobre el nivel sí. Nunca compra nada.

`${CLAUDE_SKILL_DIR}` es la carpeta de esta skill. Todo se guarda en la carpeta `trader/` del proyecto (o en `TRADER_DIR`), y cada skill lee lo que escribió la anterior.

```bash
python3 "${CLAUDE_SKILL_DIR}/entry.py" check GGAL.BA --write                 # rango de apertura, velas de 5m
python3 "${CLAUDE_SKILL_DIR}/entry.py" check BTC-USD --anchor 00:00          # cripto desde 00:00 UTC
python3 "${CLAUDE_SKILL_DIR}/entry.py" check AAPL --setup level --level 330
python3 "${CLAUDE_SKILL_DIR}/entry.py" check ETH-USD --setup breakout --lookback 20 --interval 1h
python3 "${CLAUDE_SKILL_DIR}/entry.py" check YPFD.BA --setup breakout --interval 1d   # swing
python3 "${CLAUDE_SKILL_DIR}/entry.py" watch TSLA --until 15:30              # hasta que dispare o venza
python3 "${CLAUDE_SKILL_DIR}/entry.py" watchlist                             # hits de trader/watchlist.json
```

Otros: `--or-minutes`, `--min-volume-x 1.5` (volumen de la vela gatillo vs promedio), `--json`, `--offline`, `--now` (UTC; con `watch` reproduce el día vela por vela).

## La regla

- **Rango de apertura (orb)**: máximo y mínimo de los primeros minutos de la sesión de hoy (15 por defecto; 30 en BYMA; 60 desde `--anchor` en 24h). El nivel es el máximo.
- **Nivel**: un precio que da el usuario o el escáner.
- **Ruptura**: el máximo de las `--lookback` velas anteriores.
- **Gatillo**: la primera vela cerrada que CIERRA sobre el nivel. La hora es el cierre de esa vela, en hora local del mercado.
- **Ventana**: en intradía de mercados con sesión, nada después de `no_entries_after` del config o del valor del mercado (15:30 NY, 16:30 BYMA). Cripto y forex no vencen salvo `--until`.
- Una señal de más de una vela de antigüedad se avisa: una entrada tarde es otro trade.

## Pasos

1. Revisá `/trader-news` del activo antes.
2. `check`, y contale al usuario el estado en una línea.
3. Para esperar: `watch` en segundo plano o `check --write` en un `/loop`.
4. Al disparar: hora y precio, y que no se compró nada. Siguiente: `/trader-exit`, ANTES de cualquier compra.

## Reglas que no cambian

- Herramienta de investigación y educación, no asesoramiento financiero. Un PASS es un control de reglas, no una recomendación.
- Nada en este paquete ejecuta operaciones, se conecta a un broker o exchange, ni pide claves, contraseñas o API keys. Si el usuario pega una clave, pedile que borre el mensaje y la regenere.
- Los tickets se cargan a mano, por el usuario, en su propia plataforma.
- Nunca inventes cifras: si falta un dato, decí "sin dato". Separá hechos (con fuente y fecha), estimaciones y suposiciones.
- Sin corto, margen ni apalancamiento (futuros) salvo que el config lo permita y el usuario lo confirme.
- Todo se expresa solo en dólares (USD).
- Los datos gratuitos (Yahoo, Binance, Google News) son no oficiales y con demora.
