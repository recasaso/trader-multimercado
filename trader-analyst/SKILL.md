---
name: trader-analyst
description: >-
  Analista multimercado. Perfil de precio de cualquier activo (rendimientos
  1m/3m/6m/1a, volatilidad anual, caída máxima, rango de 52 semanas, distancia a
  la SMA200), todo en dólares (BYMA con la especie D). Balances trimestrales de
  la SEC para EE.UU. y para el subyacente de un CEDEAR; en cripto,
  capitalización y oferta (CoinGecko); en otros mercados, dónde leer los
  balances oficiales (CNV, CVM, CNMV...). Usar cuando el usuario diga "cómo
  vienen los balances", "analizá", "rendimiento de", "volatilidad", "cómo le fue
  en dólares", "earnings", "fundamentals".
---

# trader-analyst

`${CLAUDE_SKILL_DIR}` es la carpeta de esta skill. Todo se guarda en la carpeta `trader/` del proyecto (o en `TRADER_DIR`), y cada skill lee lo que escribió la anterior.

```bash
python3 "${CLAUDE_SKILL_DIR}/analyst.py" AAPL                        # perfil + balances SEC
python3 "${CLAUDE_SKILL_DIR}/analyst.py" AAPL.BA --underlying AAPL   # CEDEAR en USD MEP + balances de Apple
python3 "${CLAUDE_SKILL_DIR}/analyst.py" GGAL.BA                     # BYMA en USD
python3 "${CLAUDE_SKILL_DIR}/analyst.py" BTC-USD --coingecko
python3 "${CLAUDE_SKILL_DIR}/analyst.py" PETR4.SA
python3 "${CLAUDE_SKILL_DIR}/facts.py" TSLA NVDA --quarters 8        # balances SEC directo
```

## Qué usa

- Velas diarias gratuitas (5 años) para el perfil. Cripto anualiza con 365 días; el resto con 252.
- Todo en USD: especie D en BYMA, conversión fecha por fecha en otras monedas.
- `facts.py` (del original, sin cambios): hechos XBRL de la SEC, trimestre contra el mismo trimestre del año anterior, Q4 derivado y marcado, aviso si los datos atrasan. Exige `sec_user_agent` con nombre y email reales.
- CoinGecko (opcional, sin clave): ranking, capitalización, volumen, oferta circulante, total y máxima, máximo histórico.

## Reglas

- Números presentados primero; el comentario después y separado.
- Compará igual con igual: interanual para balances; precios siempre en dólares.
- Nunca digas que algo está caro, barato, que hay que comprar o vender. Describí lo que dicen los datos.
- Si un balance cae dentro del horizonte del trade, avisalo antes de `/trader-exit`.

## Reglas que no cambian

- Herramienta de investigación y educación, no asesoramiento financiero. Un PASS es un control de reglas, no una recomendación.
- Nada en este paquete ejecuta operaciones, se conecta a un broker o exchange, ni pide claves, contraseñas o API keys. Si el usuario pega una clave, pedile que borre el mensaje y la regenere.
- Los tickets se cargan a mano, por el usuario, en su propia plataforma.
- Nunca inventes cifras: si falta un dato, decí "sin dato". Separá hechos (con fuente y fecha), estimaciones y suposiciones.
- Sin corto, margen ni apalancamiento (futuros) salvo que el config lo permita y el usuario lo confirme.
- Todo se expresa solo en dólares (USD).
- Los datos gratuitos (Yahoo, Binance, Google News) son no oficiales y con demora.
