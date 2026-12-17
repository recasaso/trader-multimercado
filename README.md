# Trader Multimercado

12 skills de Claude para operar con método en **cualquier mercado**: acciones de EE.UU., BYMA y CEDEARs, B3, BMV, Europa, Asia, **cripto 24/7**, forex y futuros. Escanean gráficos, leen noticias, marcan la entrada, fijan stop y objetivo antes de entrar, simulan 10.000 veces el trade, dimensionan la posición a tu pérdida máxima y controlan tus reglas de riesgo.

Es una adaptación del formato de [day-trader-skill](https://github.com/Jakeschincariol/day-trader-skill) (MIT, Jake Schincariol), pensado originalmente para intradía en EE.UU., con tres cambios de fondo:

1. **Multimercado.** Cada mercado tiene su moneda, lote, tick, horario y ventana. El horario de cada día sale de la propia fuente de datos (inicio, fin y huso de cada sesión), así que feriados y horario de verano de cualquier bolsa ya vienen incluidos. Cripto corre 24/7 por día UTC; forex y futuros 24/5.
2. **Todo en dólares.** Precios, límites, costos y pérdidas se expresan solo en USD. En BYMA se usa la especie D de cada ticker (GGAL.BA -> GGALD.BA, que cotiza en dólares MEP); cualquier otra moneda (reales, euros, yenes...) se convierte fecha por fecha con el tipo de cambio de Yahoo.
3. **Sin broker.** El ejecutor de órdenes del original se reemplaza por `trader-ticket`: un ticket para que **vos** lo cargues en tu plataforma, más un diario de lo cargado. Nada en este paquete se conecta a un broker o exchange, pide claves ni envía órdenes.

Gratis, sin registro, sin API keys. Python 3.8+ solo con la librería estándar.

## Instalar

Pegá esto en Claude:

```
https://github.com/recasaso/trader-multimercado

install skill
```

En claude.ai (web o app de escritorio): descargá [`instalar/trader-multimercado-skill-claude.zip`](instalar/trader-multimercado-skill-claude.zip) y subilo en **Plugins** (barra lateral, o claude.ai/plugins) > **Add** > **Upload plugin**. Si en tu barra lateral todavía ves **Customize**: Customize > Skills > **+** > Create skill > **Upload a skill**. Requiere tener activado "Crear y editar archivos" (ejecución de código) en Configuración. Fuente: [centro de ayuda de Claude](https://support.claude.com/en/articles/12512180-use-skills-in-claude), consultado el 17/12/2026. Es una sola skill que reúne las 12 herramientas.

En Claude Code, como plugin:

```
/plugin marketplace add recasaso/trader-multimercado
/plugin install trader-multimercado@trader-multimercado
```

O copiando las carpetas:

```bash
git clone https://github.com/recasaso/trader-multimercado.git
cd trader-multimercado
cp -r trader-* ~/.claude/skills/          # global
cp -r trader-* .claude/skills/            # solo este proyecto
```

En Windows: `xcopy /E /I trader-* %USERPROFILE%\.claude\skills\` o copiá las carpetas a mano. En claude.ai, usá el zip de `instalar/` (ver arriba).

Sin Claude Code: pegá cualquier `SKILL.md` al inicio de un chat y funciona como modo de trabajo, sin las herramientas de Python.

## Las doce

| comando | qué hace |
| --- | --- |
| `/trader-mercados` | Qué mercado es, si está abierto, lote, tick y de dónde sale el precio en dólares. |
| `/trader-scanner` | Setups diarios (ruptura de 20, bandera, media de 20, sobreventa, rebote) y rupturas del rango de apertura, con listas de partida por mercado. |
| `/trader-news` | Titulares de Yahoo y Google News en el idioma del mercado, 8-K de la SEC, etiquetados, con la variación del día. |
| `/trader-entry` | La vela cerrada que confirma el setup: rango de apertura, nivel o ruptura, en cualquier temporalidad. |
| `/trader-exit` | Stop y objetivo antes de entrar: rango, %, ATR, mínimo de N velas; objetivos en R. |
| `/trader-timemachine` | 10.000 réplicas del plan con las velas del propio activo + historial real de la misma regla. |
| `/trader-budget` | Tamaño por pérdida máxima, con lote, multiplicador y comisiones, en USD. |
| `/trader-risk` | PASS o BLOCK contra tus límites del trade y del día. |
| `/trader-ticket` | Ticket para cargar a mano, diario de lo cargado, ejecuciones y cierre. |
| `/trader-alerts` | Alertas de stop, objetivo, %, hora local y apertura; cotizaciones. |
| `/trader-analyst` | Perfil de precio en USD, balances SEC, datos cripto, fuentes oficiales por país. |
| `/trader-pelosi` | Operaciones declaradas por congresistas de EE.UU. (herramienta original, sin cambios). |

## El circuito

Todo queda en una carpeta `trader/` del proyecto (o en `TRADER_DIR`) y cada skill lee lo que escribió la anterior:

```
scanner -> news -> entry -> exit -> timemachine -> budget -> risk -> ticket   (un trade)
alerts: stop, objetivo, cerrar antes                                           (mientras está abierto)
news / analyst / mercados                                                      (cuando haga falta)
```

## Ejemplos con datos reales (17/12/2026)

**BYMA en dólares, swing.** GGAL.BA se lee como GGALD.BA (especie D, USD MEP): entrada 3,30 USD, stop en el mínimo de 10 ruedas (2,68), objetivo 2R (4,54). Con presupuesto de 5.000 USD y pérdida máxima de 50 USD por trade, `size.py` propone 80 acciones: costo 264 USD, pérdida en el stop 49,60 USD.

**Cripto.** BTC-USD a 45.000, stop 3%, objetivo 2R, en velas diarias: la máquina del tiempo (10.000 réplicas, semilla 19, 20 velas) da objetivo primero 34,0%, stop primero 65,4%, y la misma regla de ruptura de 20 días disparó 38 veces en 5 años (15 objetivo, 23 stop): "cerca del punto de equilibrio". El tamaño lo limita el tope cripto (20% del presupuesto): 0,0222 BTC.

**Acciones de EE.UU., intradía.** AAPL el 16/12/2026: rango de apertura 323,20 - 326,65; la vela de las 10:05 cerró en 326,68 y disparó. Stop en el medio del rango (324,92), objetivo 2R (330,20), cerrar antes de las 15:55.

## Herramientas

```bash
python3 trader-mercados/mercados.py info GGAL.BA
python3 trader-scanner/scan.py daily --market crypto
python3 trader-scanner/scan.py orb --market byma
python3 trader-entry/entry.py check BTC-USD --setup breakout --interval 1h --write
python3 trader-exit/exit.py plan --stop atr:1.5 --target 2R --write
python3 trader-timemachine/timemachine.py run --write
python3 trader-budget/size.py --write
python3 trader-risk/check.py
python3 trader-ticket/ticket.py show
python3 trader-alerts/alerts.py add --from-plan
python3 trader-analyst/analyst.py AAPL.BA --underlying AAPL
python3 -m unittest discover -s tests -v       # 14 pruebas offline con velas reales guardadas
```

`core/tm_core.py` es la librería común (mercados, datos en USD, indicadores). Cada skill lleva una copia para funcionar sola; después de editarla, corré `python3 build.py`.

## Fuentes de datos

| fuente | qué | nota |
| --- | --- | --- |
| Yahoo Finance (chart, spark, RSS) | velas, cotizaciones, horarios de sesión, especies D de BYMA, tipos de cambio, titulares | no oficial, gratis, con demora |
| Binance (klines públicas) | velas cripto si escribís `BTCUSDT` | opcional, sin clave |
| Google News RSS | titulares por idioma y país | |
| SEC EDGAR | balances y 8-K de EE.UU. | pide tu nombre y email en `sec_user_agent` |
| CoinGecko | capitalización y oferta cripto | opcional |
| Nasdaq Trader, House Clerk | universo de EE.UU., reportes del Congreso | |

## Lo que nunca hace

- No ejecuta operaciones, no se conecta a brokers ni exchanges, no pide ni guarda claves.
- No inventa datos: lo que falta dice "sin dato" (por ejemplo, un multiplicador de futuro que no cargaste).
- No muestra pesos ni otras monedas: todo en USD.
- No dice qué comprar o vender. Un hit, un PASS o un buen veredicto son controles y estadísticas, no recomendaciones.
- Sin corto, margen ni apalancamiento salvo que lo habilites en el config.

Herramienta de investigación y educación. No constituye asesoramiento financiero. La mayoría de quienes hacen trading de corto plazo pierden dinero; dimensionar por pérdida máxima achica cada pérdida, no hace ganador a un trade.

## Licencia

MIT. Incluye código del proyecto original (`trader-analyst/facts.py`, `trader-pelosi/ptr.py`) bajo su licencia MIT; ver `LICENSE`.
