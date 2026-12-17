---
name: trader-alerts
description: >-
  Alertas de precio y horario multimercado. Convierte el plan en alertas de
  stop, objetivo y "cerrar antes" de una vez, y suma alertas arriba/abajo de un
  precio, movimiento % contra el cierre anterior, una hora local del mercado o
  la apertura de la rueda; cada una suena una vez. Sabe si cada mercado está
  abierto (BYMA, NYSE, B3, cripto 24/7, forex 24/5...) y guarda cotizaciones en
  trader/prices.json. Usar cuando el usuario diga "avisame si", "alerta cuando",
  "vigilá mi stop", "está abierto", "a qué hora abre", "cotización de", "alert
  me when", "watch my stop".
---

# trader-alerts

Una alerta es un dato sobre un precio o el reloj, nunca una orden.

`${CLAUDE_SKILL_DIR}` es la carpeta de esta skill. Todo se guarda en la carpeta `trader/` del proyecto (o en `TRADER_DIR`), y cada skill lee lo que escribió la anterior.

```bash
python3 "${CLAUDE_SKILL_DIR}/alerts.py" clock GGAL.BA
python3 "${CLAUDE_SKILL_DIR}/alerts.py" add --from-plan
python3 "${CLAUDE_SKILL_DIR}/alerts.py" add --symbol BTC-USD --below 43650     # niveles en USD
python3 "${CLAUDE_SKILL_DIR}/alerts.py" add --symbol AAPL --above 330 --rearm
python3 "${CLAUDE_SKILL_DIR}/alerts.py" add --symbol YPFD.BA --pct 4 --direction down
python3 "${CLAUDE_SKILL_DIR}/alerts.py" add --symbol GGAL.BA --opening-bell
python3 "${CLAUDE_SKILL_DIR}/alerts.py" add --symbol AAPL --at 15:55 --label "cerrar"
python3 "${CLAUDE_SKILL_DIR}/alerts.py" check                    # exit 0 = algo sonó
python3 "${CLAUDE_SKILL_DIR}/alerts.py" quote GGAL.BA BTC-USD --write
python3 "${CLAUDE_SKILL_DIR}/alerts.py" quote --holdings --write
python3 "${CLAUDE_SKILL_DIR}/alerts.py" list
python3 "${CLAUDE_SKILL_DIR}/alerts.py" reset ggal.ba-bell
```

## Tipos

| tipo | suena cuando | vuelve a sonar |
| --- | --- | --- |
| `above` / `target` | precio en o sobre el nivel | con `reset`, o solo con `--rearm` si volvió abajo |
| `below` / `stop` | precio en o bajo el nivel | igual |
| `pct_move` | se movió X% contra el cierre anterior | una vez por día |
| `time` | pasó esa hora local del mercado con la rueda abierta (siempre en 24h) | una vez por día |
| `opening_bell` | abrió la rueda (mercados con sesión) | una vez por día |

Las alertas `--from-plan` de un plan intradía valen solo ese día.

## Pasos

1. Después de `/trader-exit`, `add --from-plan` y confirmá las alertas.
2. `check` cada pocos minutos con una tarea programada o `/loop`. Es una cotización con demora: el precio puede pasar un nivel entre dos controles.
3. Decí lo que sonó en una línea. Si sonó el stop o el objetivo, preguntá si se ejecutó y registralo con `/trader-ticket fill`. Nunca actúes por el usuario.

## Reglas que no cambian

- Herramienta de investigación y educación, no asesoramiento financiero. Un PASS es un control de reglas, no una recomendación.
- Nada en este paquete ejecuta operaciones, se conecta a un broker o exchange, ni pide claves, contraseñas o API keys. Si el usuario pega una clave, pedile que borre el mensaje y la regenere.
- Los tickets se cargan a mano, por el usuario, en su propia plataforma.
- Nunca inventes cifras: si falta un dato, decí "sin dato". Separá hechos (con fuente y fecha), estimaciones y suposiciones.
- Sin corto, margen ni apalancamiento (futuros) salvo que el config lo permita y el usuario lo confirme.
- Todo se expresa solo en dólares (USD).
- Los datos gratuitos (Yahoo, Binance, Google News) son no oficiales y con demora.
