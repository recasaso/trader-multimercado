---
name: trader-news
description: >-
  Monitor de noticias multimercado. Junta titulares de Yahoo Finance y Google
  News en el idioma y país de cada mercado (español para BYMA y BMV, portugués
  para B3, etc.), y los 8-K de la SEC para acciones de EE.UU.; etiqueta cada
  titular (balance, fusión, regulación, macro, dividendo, calificación, y en
  cripto hackeos, ETF/listados y eventos de red) y muestra cuánto se mueve el
  activo hoy. Usar cuando el usuario diga "noticias de", "qué pasó con", "por
  qué sube/baja", "news on", "what moved", "hay algo de BTC", o antes de entrar
  a un trade.
---

# trader-news

`${CLAUDE_SKILL_DIR}` es la carpeta de esta skill. Todo se guarda en la carpeta `trader/` del proyecto (o en `TRADER_DIR`), y cada skill lee lo que escribió la anterior.

```bash
python3 "${CLAUDE_SKILL_DIR}/news.py" --tickers GGAL.BA,YPFD.BA --hours 24
python3 "${CLAUDE_SKILL_DIR}/news.py" --tickers BTC-USD,ETH-USD --hours 12
python3 "${CLAUDE_SKILL_DIR}/news.py" --tickers AAPL --sec            # + 8-K (pide sec_user_agent)
python3 "${CLAUDE_SKILL_DIR}/news.py" --watchlist
python3 "${CLAUDE_SKILL_DIR}/news.py" --query "BCRA tasas dólar" --lang es-AR
```

## Fuentes

- Yahoo Finance RSS por ticker (inglés).
- Google News RSS por nombre de la empresa o del activo, con idioma y país del mercado (`--lang` para forzar).
- SEC EDGAR, 8-K recientes, solo EE.UU. La SEC exige identificarse: `sec_user_agent` = "Nombre email" en `trader/config.json` o `SEC_USER_AGENT`.
- El movimiento de hoy sale de las velas diarias del activo.

Si una fuente no responde, lo dice en una línea de aviso y sigue con las otras.

## Pasos

1. Corré la búsqueda para los tickers del trade o de la watchlist.
2. Resumí en una línea por activo: qué se publicó, a qué hora local, con qué etiqueta, y cuánto se mueve hoy.
3. Si hay un balance, una reunión de banco central o un evento de red dentro del horizonte del trade, decilo antes de `/trader-exit`: un stop no protege contra un gap.
4. Un titular no es una señal: leé la nota antes de sacar conclusiones.

## Reglas que no cambian

- Herramienta de investigación y educación, no asesoramiento financiero. Un PASS es un control de reglas, no una recomendación.
- Nada en este paquete ejecuta operaciones, se conecta a un broker o exchange, ni pide claves, contraseñas o API keys. Si el usuario pega una clave, pedile que borre el mensaje y la regenere.
- Los tickets se cargan a mano, por el usuario, en su propia plataforma.
- Nunca inventes cifras: si falta un dato, decí "sin dato". Separá hechos (con fuente y fecha), estimaciones y suposiciones.
- Sin corto, margen ni apalancamiento (futuros) salvo que el config lo permita y el usuario lo confirme.
- Todo se expresa solo en dólares (USD).
- Los datos gratuitos (Yahoo, Binance, Google News) son no oficiales y con demora.
