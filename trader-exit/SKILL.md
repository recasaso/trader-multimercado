---
name: trader-exit
description: >-
  Planificador de salida multimercado. Fija el stop y el objetivo ANTES de
  entrar: stop en el medio o el mínimo del rango de apertura, un precio, un
  porcentaje, K veces el ATR o el mínimo de las últimas N velas; objetivo en
  múltiplos de R o un precio. Redondea al tick del mercado (o deja decimales
  libres en cripto), rechaza stops imposibles o demasiado ajustados y explica
  por qué, y en intradía con sesión agrega la hora de cierre obligatoria.
  Escribe trader/plan.json. Usar cuando el usuario diga "dónde pongo el stop",
  "stop loss", "objetivo", "take profit", "plan de salida", "cuánto es 1R",
  "risk reward", o después de /trader-entry.
---

# trader-exit

`${CLAUDE_SKILL_DIR}` es la carpeta de esta skill. Todo se guarda en la carpeta `trader/` del proyecto (o en `TRADER_DIR`), y cada skill lee lo que escribió la anterior.

```bash
python3 "${CLAUDE_SKILL_DIR}/exit.py" plan --write                         # desde trader/entry.json: or-mid y 2R
python3 "${CLAUDE_SKILL_DIR}/exit.py" plan --stop atr:1.5 --target 2R --write
python3 "${CLAUDE_SKILL_DIR}/exit.py" plan --stop swing:10 --target 3R --interval 1d
python3 "${CLAUDE_SKILL_DIR}/exit.py" plan --symbol BTC-USD --entry 45000 --stop pct:3 --target 2R --style swing --interval 1d --write
python3 "${CLAUDE_SKILL_DIR}/exit.py" show
```

## Stops y objetivos

| stop | dónde |
| --- | --- |
| `or-mid` | punto medio del rango de apertura (por defecto en orb) |
| `or-low` | mínimo del rango |
| `price:X` | tu precio |
| `pct:X` | X% bajo la entrada |
| `atr:K` | K x ATR14 de las velas hasta la entrada |
| `swing:N` | mínimo de las últimas N velas, un tick abajo |

Objetivo: `1R`, `1.5R`, `2R` (por defecto), `3R` o `price:X`. El stop se redondea alejándose de la entrada; el objetivo, al tick más cercano.

- **Rechaza**: stop en o sobre la entrada, objetivo en o bajo ella, riesgo menor a 0,05% (no sobrevive al spread), entrada que no disparó (salvo `--entry`).
- **Estilo**: intradía si las velas son intradía, swing si son diarias (`--style` para forzar). En intradía de mercados con sesión agrega "cerrar antes" (15:55 NY, 16:55 BYMA o `flat_by` del config). Cripto y forex no tienen cierre: usá `--time-stop N` velas si querés un límite de tiempo.

## Pasos

1. Corré `plan --write` justo después del gatillo (o con `--entry` para planear antes).
2. Leé al usuario entrada, stop y su regla, objetivo, riesgo por unidad y reward:risk.
3. Si rechaza, decí el motivo y la solución. Nunca aflojes una regla por tu cuenta.
4. Decí una vez que un stop es un plan, no una garantía.
5. Siguiente: `/trader-timemachine`, después `/trader-budget`.

## Reglas que no cambian

- Herramienta de investigación y educación, no asesoramiento financiero. Un PASS es un control de reglas, no una recomendación.
- Nada en este paquete ejecuta operaciones, se conecta a un broker o exchange, ni pide claves, contraseñas o API keys. Si el usuario pega una clave, pedile que borre el mensaje y la regenere.
- Los tickets se cargan a mano, por el usuario, en su propia plataforma.
- Nunca inventes cifras: si falta un dato, decí "sin dato". Separá hechos (con fuente y fecha), estimaciones y suposiciones.
- Sin corto, margen ni apalancamiento (futuros) salvo que el config lo permita y el usuario lo confirme.
- Todo se expresa solo en dólares (USD).
- Los datos gratuitos (Yahoo, Binance, Google News) son no oficiales y con demora.
