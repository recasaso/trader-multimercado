---
name: trader-mercados
description: >-
  Mercados y tipo de cambio. Reconoce el mercado de cualquier ticker (EE.UU.,
  BYMA y CEDEARs, B3, BMV, BME, Londres, Xetra, París, Toronto, Tokio, Hong
  Kong, Sídney, cripto 24/7, forex 24/5 y futuros), dice si está abierto con el
  horario real que informa la fuente (feriados y horario de verano incluidos), y
  da moneda, lote y tick. Todo se expresa en dólares: en BYMA usa la especie D
  (USD MEP) y cualquier otra moneda se convierte fecha por fecha. Usar cuando el
  usuario diga "qué mercado es", "está abierto", "a qué hora abre", "en qué
  moneda cotiza", "market hours", "is the market open", o antes de operar en un
  mercado nuevo.
---

# trader-mercados

La capa común del paquete. Todas las demás skills usan la misma detección de mercado y el mismo reloj: el horario sale de la fuente de datos de cada día (Yahoo informa inicio, fin y huso de cada sesión), así que no hay tablas de feriados que mantener.

`${CLAUDE_SKILL_DIR}` es la carpeta de esta skill. Todo se guarda en la carpeta `trader/` del proyecto (o en `TRADER_DIR`), y cada skill lee lo que escribió la anterior.

```bash
python3 "${CLAUDE_SKILL_DIR}/mercados.py" list                       # mercados incluidos
python3 "${CLAUDE_SKILL_DIR}/mercados.py" info GGAL.BA               # mercado, moneda, reloj, último precio
python3 "${CLAUDE_SKILL_DIR}/mercados.py" info BTC --market crypto   # BTC -> BTC-USD
```

## Cómo se escribe un ticker

| mercado | ejemplo | nota |
| --- | --- | --- |
| EE.UU. | AAPL, SPY, BRK-B | sin sufijo |
| BYMA | GGAL.BA, AAPL.BA (CEDEAR) | se usa la especie D: GGALD.BA, AAPLD.BA (USD MEP) |
| B3, BMV, BME, LSE, Xetra, París, TSX, Tokio, HK, ASX | PETR4.SA, WALMEX.MX, SAN.MC, VOD.L, SAP.DE, MC.PA, RY.TO, 7203.T, 0700.HK, BHP.AX | sufijo de Yahoo |
| Cripto | BTC-USD (Yahoo) o BTCUSDT (Binance) | 24/7, fraccionable |
| Forex | EURUSD=X | 24/5, lote 1.000 (micro) |
| Futuros | ES=F, CL=F, GC=F | apalancados: requieren `allow_leverage` |

Mercados propios o correcciones (lote, tick, ventana de entrada): `trader/mercados.json`, mismo formato que `MARKETS` en `tm_core.py`.

## Todo en dólares

Todo el paquete muestra precios y montos solo en USD:

- **BYMA**: se usa la especie D del mismo ticker (GGAL.BA -> GGALD.BA), que cotiza en dólares MEP. Si la especie D no tiene datos suficientes, las velas en pesos se dividen por el MEP implícito de GGAL (GGAL.BA / GGALD.BA), fecha por fecha.
- **Otras monedas** (BRL, EUR, GBP, JPY...): se dividen por el tipo de cambio de Yahoo `USD<MONEDA>=X` de cada fecha (peniques de Londres / 100).
- `info` dice qué se hizo en la línea "En dólares". Para fijar un tipo de cambio (o trabajar offline): `fx.manual` en el config, en unidades por dólar (`{"BRL": 5.6}`).

## Pasos

1. Ante un ticker nuevo, `info` para confirmar mercado, especie en dólares y si está abierto.
2. En BYMA, operá la especie D que muestra (por ejemplo GGALD.BA): es la que se carga en el broker en dólares.

## Reglas que no cambian

- Herramienta de investigación y educación, no asesoramiento financiero. Un PASS es un control de reglas, no una recomendación.
- Nada en este paquete ejecuta operaciones, se conecta a un broker o exchange, ni pide claves, contraseñas o API keys. Si el usuario pega una clave, pedile que borre el mensaje y la regenere.
- Los tickets se cargan a mano, por el usuario, en su propia plataforma.
- Nunca inventes cifras: si falta un dato, decí "sin dato". Separá hechos (con fuente y fecha), estimaciones y suposiciones.
- Sin corto, margen ni apalancamiento (futuros) salvo que el config lo permita y el usuario lo confirme.
- Todo se expresa solo en dólares (USD).
- Los datos gratuitos (Yahoo, Binance, Google News) son no oficiales y con demora.
