---
name: trader-timemachine
description: >-
  Máquina del tiempo multimercado. Antes de arriesgar un peso, reproduce el plan
  10.000 veces con las velas del propio activo (acciones, CEDEARs, cripto, forex
  o futuros) y re-ejecuta la misma regla en cada vez que se dio en el pasado:
  probabilidad de tocar objetivo primero, stop primero o ninguno, R promedio,
  rango del precio final y un veredicto honesto. Intradía por hora del día;
  swing con bloques de velas diarias. Usar cuando el usuario diga "corré la
  máquina del tiempo", "qué probabilidad tiene", "simulá el trade", "monte
  carlo", "backtest de este setup", "es una moneda al aire", o después de
  /trader-exit.
---

# trader-timemachine

Es una simulación con las velas del propio activo, no una predicción.

`${CLAUDE_SKILL_DIR}` es la carpeta de esta skill. Todo se guarda en la carpeta `trader/` del proyecto (o en `TRADER_DIR`), y cada skill lee lo que escribió la anterior.

```bash
python3 "${CLAUDE_SKILL_DIR}/timemachine.py" run                   # trader/plan.json, 10.000 réplicas, semilla 19
python3 "${CLAUDE_SKILL_DIR}/timemachine.py" run --write           # -> trader/timemachine.json
python3 "${CLAUDE_SKILL_DIR}/timemachine.py" run --horizon 20      # swing: 20 velas
python3 "${CLAUDE_SKILL_DIR}/timemachine.py" run --symbol BTC-USD --entry 45000 --stop 43650 --target 47700 --interval 1d --setup breakout_20d
```

Otros: `--replays`, `--seed`, `--window` (velas de tolerancia en la hora del día), `--json`, `--offline`.

## Cómo funciona

1. **Intradía** (5m, 15m...): toma las sesiones COMPLETAS anteriores al plan (60 días de 5m en Yahoo). Cada réplica recorre el resto de la sesión (o hasta "cerrar antes"); cada vela se sortea entre velas pasadas de la misma hora del día (+-2) y se escala al precio actual. En cripto y forex la "sesión" es el día UTC, o `--horizon` velas.
2. **Swing** (diaria o semanal): sortea bloques de 5 velas consecutivas de los últimos años (conserva rachas de volatilidad), por `--horizon` velas (20 por defecto, o el `time_stop` del plan).
3. Stop primero si una vela toca los dos. Un gap a través del stop cuenta -1R; en la realidad puede ser peor.
4. **Historial real**: la misma regla en el pasado (rango de apertura en intradía; rupturas en diario). Otros setups no se pueden repetir mecánicamente, y lo dice.
5. **Veredicto**: entre las réplicas que tocaron un lado, compara el % de objetivos con el equilibrio 1/(1+R): 50% a 1R, 33% a 2R. A menos de 5 puntos, "cerca del equilibrio"; 5-15, "se inclina"; más de 15, "fuertemente".

Mismos datos, mismo plan, misma semilla: mismos números. Decí la semilla con cada resultado. Rechaza con menos de 20 sesiones completas (intradía) o 120 velas (swing).

## Pasos

1. Confirmá que `trader/plan.json` es el plan de hoy.
2. `run --write`. Contá objetivo / stop / ninguno, el historial y el veredicto, en ese orden.
3. Un veredicto bueno no hace ganador a un trade. Siguiente: `/trader-budget`.

## Reglas que no cambian

- Herramienta de investigación y educación, no asesoramiento financiero. Un PASS es un control de reglas, no una recomendación.
- Nada en este paquete ejecuta operaciones, se conecta a un broker o exchange, ni pide claves, contraseñas o API keys. Si el usuario pega una clave, pedile que borre el mensaje y la regenere.
- Los tickets se cargan a mano, por el usuario, en su propia plataforma.
- Nunca inventes cifras: si falta un dato, decí "sin dato". Separá hechos (con fuente y fecha), estimaciones y suposiciones.
- Sin corto, margen ni apalancamiento (futuros) salvo que el config lo permita y el usuario lo confirme.
- Todo se expresa solo en dólares (USD).
- Los datos gratuitos (Yahoo, Binance, Google News) son no oficiales y con demora.
