---
name: trader-scanner
description: >-
  Escáner de gráficos multimercado. Busca setups en listas de cualquier mercado:
  ruptura del máximo de 20 ruedas, bandera alcista, recuperación de la media de
  20, sobreventa y rebote (velas diarias, con tendencia SMA50/SMA200), y
  rupturas del rango de apertura de hoy en velas de 5 minutos (en cripto y forex
  el rango arranca a la hora UTC que elijas). Trae listas de partida para
  EE.UU., BYMA + CEDEARs, cripto, forex, futuros, B3, BME y BMV, y escribe
  trader/watchlist.json. Usar cuando el usuario diga "escaneá el mercado",
  "buscame setups", "qué está rompiendo", "rupturas", "bull flag",
  "sobrevendidas", "scan crypto", "scan the market", "armá mi watchlist".
---

# trader-scanner

Lee muchos gráficos y lista los que cumplen una regla. Un hit es un gráfico que cumple una regla, no una recomendación de compra.

`${CLAUDE_SKILL_DIR}` es la carpeta de esta skill. Todo se guarda en la carpeta `trader/` del proyecto (o en `TRADER_DIR`), y cada skill lee lo que escribió la anterior.

```bash
python3 "${CLAUDE_SKILL_DIR}/scan.py" universe --market byma           # lista incluida -> trader/universe.txt
python3 "${CLAUDE_SKILL_DIR}/scan.py" universe --market us --full      # ~6.000 acciones de EE.UU. (Nasdaq Trader)
python3 "${CLAUDE_SKILL_DIR}/scan.py" daily --market crypto            # setups diarios
python3 "${CLAUDE_SKILL_DIR}/scan.py" daily --symbols GGAL.BA,YPFD.BA,AAPL.BA --setup breakout_20d
python3 "${CLAUDE_SKILL_DIR}/scan.py" orb --market us                  # rango de apertura de hoy (15 min)
python3 "${CLAUDE_SKILL_DIR}/scan.py" orb --market byma                # BYMA: 30 min desde las 11:00
python3 "${CLAUDE_SKILL_DIR}/scan.py" orb --market crypto --anchor 13:30   # cripto: rango desde las 13:30 UTC
```

Filtros: `--min-price`, `--min-value` (precio x volumen en la moneda del activo), `--limit`, `--show`, `--show-failed`, `--json`, `--no-write`, `--offline CARPETA`, `--now` (UTC). Código de salida 0 si hubo hits.

## Las reglas (velas diarias, con máximos y mínimos)

| setup | regla |
| --- | --- |
| `breakout_20d` | el último cierre supera el máximo de las 20 ruedas anteriores |
| `bull_flag` | subió más de 10% en las 10 ruedas previas a las últimas 5, y esas 5 cierran en un rango menor al 5% |
| `reclaim_ma20` | ayer cerró bajo su media de 20, hoy sobre ella |
| `oversold` | RSI 14 (Wilder) bajo 30 |
| `oversold_bounce` | RSI 14 ayer bajo 30 y hoy cerró arriba |

Cada hit trae la tendencia (sobre o bajo SMA50 y SMA200), el RSI y el ATR. En mercados con sesión, la vela diaria de hoy no cuenta hasta el cierre. En cripto, la vela del día UTC en curso tampoco.

## Rango de apertura (`orb`)

El rango es la primera media hora de BYMA, los primeros 15 minutos en los demás mercados con sesión (configurable con `--or-minutes`), o la primera hora desde `--anchor` en mercados 24h. Hit = la primera vela cerrada que CIERRA sobre el máximo del rango.

## Pasos

1. Elegí el mercado y corré `daily` antes de la rueda (o en cualquier momento en cripto), u `orb` con la rueda abierta.
2. Mostrá los hits con su motivo y tendencia. Nunca los presentes como compras.
3. Pasá a `/trader-news` con los hits y después a `/trader-entry`.

## Reglas que no cambian

- Herramienta de investigación y educación, no asesoramiento financiero. Un PASS es un control de reglas, no una recomendación.
- Nada en este paquete ejecuta operaciones, se conecta a un broker o exchange, ni pide claves, contraseñas o API keys. Si el usuario pega una clave, pedile que borre el mensaje y la regenere.
- Los tickets se cargan a mano, por el usuario, en su propia plataforma.
- Nunca inventes cifras: si falta un dato, decí "sin dato". Separá hechos (con fuente y fecha), estimaciones y suposiciones.
- Sin corto, margen ni apalancamiento (futuros) salvo que el config lo permita y el usuario lo confirme.
- Todo se expresa solo en dólares (USD).
- Los datos gratuitos (Yahoo, Binance, Google News) son no oficiales y con demora.
