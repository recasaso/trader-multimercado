"""tm_core: the shared library of the Trader Multimercado pack.

Standard-library Python 3.8+. Every skill folder carries its own copy of this
file (build.py copies it), so each skill works on its own.

What lives here:
- markets: presets per market (US, BYMA, B3, BME, LSE, Xetra, Tokyo, crypto,
  forex, futures...) and the detection of a symbol's market
- data: Yahoo chart JSON (any market Yahoo lists, crypto included) and,
  optionally, Binance klines for crypto. Bars come back with the sessions
  Yahoo reports for each day (start, end and UTC offset), so the clock of any
  exchange is read from the data itself, holidays and daylight saving included
- indicators: SMA, EMA, RSI (Wilder), ATR, rounding to the tick
- the trader/ folder: config with defaults, json read/write, state
- USD: every series is shown in US dollars (BYMA dollar species D, or a
  date-by-date conversion of any other currency)

Nothing in this file places, sends or routes an order.
"""

import datetime as _dt
import gzip
import json
import math
import os
import random
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

VERSION = "1.1.0"
UA = "trader-multimercado/1.0 (+https://github.com/Jakeschincariol/day-trader-skill fork)"
TRADER_DIR = os.environ.get("TRADER_DIR", "trader")

DISCLAIMER = ("Herramienta de investigación y educación. No es asesoramiento financiero "
              "ni una orden: nada en este paquete ejecuta operaciones.")

# --------------------------------------------------------------------------- #
# Markets
# --------------------------------------------------------------------------- #
# session: local exchange time "HH:MM-HH:MM" used only when Yahoo does not
# report one (offline files, a source without sessions). 24/7 and 24/5 markets
# have no flat-by and no opening bell.
# lot: minimum quantity step. 1 = whole units; 0 = fractional allowed.
# fees_pct: round-trip-agnostic cost per side, as a percent of the order. The
# defaults are 0: the user sets his broker's real cost in trader/config.json
# ("fees_pct"), the pack never assumes a commission it does not know.
MARKETS = {
    "us":      {"name": "EE.UU. (NYSE / Nasdaq)", "suffix": "", "currency": "USD",
                "session": "09:30-16:00", "tz": "America/New_York", "lot": 1, "tick": 0.01,
                "kind": "session", "or_minutes": 15, "entry_after": "09:45",
                "entry_before": "15:30", "flat_by": "15:55"},
    "byma":    {"name": "BYMA (Buenos Aires: acciones y CEDEARs)", "suffix": ".BA",
                "currency": "ARS", "session": "11:00-17:00",
                "tz": "America/Argentina/Buenos_Aires", "lot": 1, "tick": 0.01,
                "kind": "session", "or_minutes": 30, "entry_after": "11:30",
                "entry_before": "16:30", "flat_by": "16:55"},
    "b3":      {"name": "B3 (San Pablo)", "suffix": ".SA", "currency": "BRL",
                "session": "10:00-17:00", "tz": "America/Sao_Paulo", "lot": 1, "tick": 0.01,
                "kind": "session", "or_minutes": 15},
    "bmv":     {"name": "BMV (México)", "suffix": ".MX", "currency": "MXN",
                "session": "08:30-15:00", "tz": "America/Mexico_City", "lot": 1, "tick": 0.01,
                "kind": "session", "or_minutes": 15},
    "bme":     {"name": "BME (Madrid)", "suffix": ".MC", "currency": "EUR",
                "session": "09:00-17:30", "tz": "Europe/Madrid", "lot": 1, "tick": 0.001,
                "kind": "session", "or_minutes": 15},
    "lse":     {"name": "LSE (Londres)", "suffix": ".L", "currency": "GBp",
                "session": "08:00-16:30", "tz": "Europe/London", "lot": 1, "tick": 0.01,
                "kind": "session", "or_minutes": 15},
    "xetra":   {"name": "Xetra (Fráncfort)", "suffix": ".DE", "currency": "EUR",
                "session": "09:00-17:30", "tz": "Europe/Berlin", "lot": 1, "tick": 0.001,
                "kind": "session", "or_minutes": 15},
    "euronext": {"name": "Euronext París", "suffix": ".PA", "currency": "EUR",
                 "session": "09:00-17:30", "tz": "Europe/Paris", "lot": 1, "tick": 0.001,
                 "kind": "session", "or_minutes": 15},
    "tsx":     {"name": "TSX (Toronto)", "suffix": ".TO", "currency": "CAD",
                "session": "09:30-16:00", "tz": "America/Toronto", "lot": 1, "tick": 0.01,
                "kind": "session", "or_minutes": 15},
    "tse":     {"name": "Bolsa de Tokio", "suffix": ".T", "currency": "JPY",
                "session": "09:00-15:30", "tz": "Asia/Tokyo", "lot": 100, "tick": 1,
                "kind": "session", "or_minutes": 15},
    "hkex":    {"name": "Hong Kong", "suffix": ".HK", "currency": "HKD",
                "session": "09:30-16:00", "tz": "Asia/Hong_Kong", "lot": 1, "tick": 0.01,
                "kind": "session", "or_minutes": 15},
    "asx":     {"name": "ASX (Sídney)", "suffix": ".AX", "currency": "AUD",
                "session": "10:00-16:00", "tz": "Australia/Sydney", "lot": 1, "tick": 0.005,
                "kind": "session", "or_minutes": 15},
    "crypto":  {"name": "Cripto (24/7)", "suffix": "-USD", "currency": "USD",
                "session": "00:00-24:00", "tz": "UTC", "lot": 0, "tick": 0.0,
                "kind": "24x7", "or_minutes": 60},
    "forex":   {"name": "Forex (24/5)", "suffix": "=X", "currency": "",
                "session": "00:00-24:00", "tz": "UTC", "lot": 1000, "tick": 0.00001,
                "kind": "24x5", "or_minutes": 60},
    "futures": {"name": "Futuros (CME y otros)", "suffix": "=F", "currency": "USD",
                "session": "00:00-24:00", "tz": "America/New_York", "lot": 1, "tick": 0.0,
                "kind": "24x5", "or_minutes": 60, "leveraged": True},
}

# Contract multipliers (USD per 1.0 of the quoted price) for the most traded
# CME futures. Anything else: set "multipliers" in trader/config.json.
MULTIPLIERS = {"ES=F": 50, "NQ=F": 20, "YM=F": 5, "RTY=F": 50, "MES=F": 5, "MNQ=F": 2,
               "CL=F": 1000, "GC=F": 100, "SI=F": 5000}

INSTRUMENT_MARKET = {"CRYPTOCURRENCY": "crypto", "CURRENCY": "forex", "FUTURE": "futures"}


def load_markets(path=None):
    """Presets plus the user's own markets or overrides (trader/mercados.json)."""
    out = {k: dict(v) for k, v in MARKETS.items()}
    path = path or os.path.join(TRADER_DIR, "mercados.json")
    extra = read_json(path, {})
    for k, v in (extra or {}).items():
        if k.startswith("_"):
            continue
        out[k] = dict(out.get(k, {}), **v)
    return out


def market_of(symbol, meta=None, markets=None, force=None):
    """Return (key, preset) for a symbol. Order: --market, Yahoo's instrument
    type, then the longest matching suffix, else 'us'."""
    markets = markets or load_markets()
    if force:
        if force not in markets:
            raise SystemExit("Mercado desconocido: %s. Opciones: %s" % (force, ", ".join(sorted(markets))))
        return force, markets[force]
    if meta and meta.get("instrumentType") in INSTRUMENT_MARKET:
        k = INSTRUMENT_MARKET[meta["instrumentType"]]
        return k, markets[k]
    s = symbol.upper()
    if s.endswith(("USDT", "USDC", "BUSD")) and "." not in s and "-" not in s:
        return "crypto", markets["crypto"]
    best = None
    for k, m in markets.items():
        suf = (m.get("suffix") or "").upper()
        if suf and s.endswith(suf) and (best is None or len(suf) > len(markets[best]["suffix"])):
            best = k
    if best:
        return best, markets[best]
    return "us", markets["us"]


def is_24h(preset):
    return preset.get("kind") in ("24x7", "24x5")


# --------------------------------------------------------------------------- #
# Small helpers
# --------------------------------------------------------------------------- #

def read_json(path, default=None):
    try:
        if str(path).endswith(".gz"):
            with gzip.open(path, "rt", encoding="utf-8") as fh:
                return json.load(fh)
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return default
    except json.JSONDecodeError as e:
        raise SystemExit("No pude leer %s: JSON inválido (%s)." % (path, e))


def write_json(path, data):
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    os.replace(tmp, path)


def tpath(*parts):
    return os.path.join(TRADER_DIR, *parts)


DEFAULT_CONFIG = {
    "budget": 5000,
    "cash_buffer_pct": 10,
    "max_position_pct": 25,
    "max_order": 2000,
    "min_order": 5,
    "max_loss_per_trade": 50,
    "max_daily_loss": 150,
    "max_trades_per_day": 3,
    "max_orders_per_day": 10,
    "min_reward_risk": 1.5,
    "require_stop": True,
    "fees_pct": 0.0,
    "style": "swing",
    "blocked": [],
    "allow_short": False,
    "allow_margin": False,
    "allow_leverage": False,
    "markets_allowed": [],
    "max_crypto_pct": 20,
    "fx": {"manual": {}},
    "sec_user_agent": "",
}


def load_config(path=None):
    path = path or tpath("config.json")
    cfg = dict(DEFAULT_CONFIG)
    user = read_json(path, None)
    if user:
        for k, v in user.items():
            if k.startswith("_"):
                continue
            if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                cfg[k] = dict(cfg[k], **v)
            else:
                cfg[k] = v
    cfg["_found"] = user is not None
    return cfg


def now_utc(pinned=None):
    """Current UTC time, or a pinned ISO time ('2026-12-17 14:30Z' or with an
    offset). A pinned time without zone is read as UTC."""
    if pinned:
        s = pinned.strip().replace("Z", "+00:00").replace(" ", "T", 1)
        d = _dt.datetime.fromisoformat(s)
        if d.tzinfo is None:
            d = d.replace(tzinfo=_dt.timezone.utc)
        return d.astimezone(_dt.timezone.utc)
    return _dt.datetime.now(_dt.timezone.utc)


def ts_local(ts, offset):
    return _dt.datetime.fromtimestamp(ts + offset, _dt.timezone.utc).replace(tzinfo=None)


def fmt_local(ts, offset, with_date=False):
    d = ts_local(ts, offset)
    return d.strftime("%Y-%m-%d %H:%M" if with_date else "%H:%M")


def hm_to_min(s):
    h, m = s.split(":")
    return int(h) * 60 + int(m)


def round_to_tick(x, tick, mode="nearest"):
    if not tick:
        # fractional assets: keep 8 significant digits
        if x == 0:
            return 0.0
        digits = max(2, 8 - int(math.floor(math.log10(abs(x)))) - 1)
        return round(x, digits)
    n = x / tick
    if mode == "down":
        n = math.floor(n + 1e-9)
    elif mode == "up":
        n = math.ceil(n - 1e-9)
    else:
        n = math.floor(n + 0.5)
    dec = max(0, -int(math.floor(math.log10(tick)))) if tick < 1 else 0
    return round(n * tick, dec + 2)


def price_str(x):
    if x is None:
        return "sin dato"
    ax = abs(x)
    if ax >= 1000:
        return "{:,.2f}".format(x)
    if ax >= 100:
        return "{:.2f}".format(x)
    if ax >= 1:
        s = "{:.4f}".format(x).rstrip("0")
        return s if len(s.split(".")[1]) >= 2 else "{:.2f}".format(x)
    return "{:.6f}".format(x).rstrip("0").rstrip(".")


def money(x, cur=""):
    if x is None:
        return "sin dato"
    s = "{:,.2f}".format(x)
    return (s + " " + cur).strip()


# --------------------------------------------------------------------------- #
# HTTP
# --------------------------------------------------------------------------- #

def http_get(url, headers=None, tries=3, pause=0.4, timeout=20):
    h = {"User-Agent": UA, "Accept": "*/*"}
    h.update(headers or {})
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=h)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = r.read()
                if r.headers.get("Content-Encoding") == "gzip":
                    data = gzip.decompress(data)
                return data
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (429, 500, 502, 503, 504):
                time.sleep(pause * (3 ** i))
                continue
            raise
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            last = e
            time.sleep(pause * (3 ** i))
    raise last


# --------------------------------------------------------------------------- #
# Bars
# --------------------------------------------------------------------------- #

INTERVAL_SEC = {"1m": 60, "2m": 120, "5m": 300, "15m": 900, "30m": 1800, "60m": 3600,
                "1h": 3600, "90m": 5400, "1d": 86400, "1wk": 604800}


class Series:
    """Bars of one symbol: list of dicts t,o,h,l,c,v (t = bar start, UTC epoch),
    plus meta and the sessions Yahoo reported (start, end, gmtoffset)."""

    def __init__(self, symbol, interval, bars, meta=None, sessions=None, source="yahoo"):
        self.symbol = symbol
        self.interval = interval
        self.step = INTERVAL_SEC.get(interval, 300)
        self.bars = bars
        self.meta = meta or {}
        self.sessions = sessions or []
        self.source = source

    @property
    def offset(self):
        return int(self.meta.get("gmtoffset") or 0)

    @property
    def currency(self):
        return self.meta.get("currency") or ""

    def offset_at(self, ts):
        for s in self.sessions:
            if s["start"] - 86400 <= ts <= s["end"] + 86400:
                if s["start"] <= ts < s["end"] + 1:
                    return s["gmtoffset"]
        return self.offset

    def last_price(self):
        p = self.meta.get("regularMarketPrice")
        if p is None and self.bars:
            p = self.bars[-1]["c"]
        return p

    def closed_bars(self, now_ts):
        """Bars whose end is at or before now (a live bar is never used)."""
        return [b for b in self.bars if b["t"] + self.step <= now_ts + 1]

    def by_session(self):
        """Group intraday bars by the reported sessions. Returns list of
        (session, bars). Bars outside any session are dropped."""
        out = []
        if not self.sessions:
            # 24h data without sessions: group by UTC date
            groups = {}
            for b in self.bars:
                d = _dt.datetime.utcfromtimestamp(b["t"]).date()
                groups.setdefault(d, []).append(b)
            for d in sorted(groups):
                st = int(_dt.datetime(d.year, d.month, d.day, tzinfo=_dt.timezone.utc).timestamp())
                out.append(({"start": st, "end": st + 86400, "gmtoffset": 0}, groups[d]))
            return out
        i = 0
        bars = self.bars
        for s in self.sessions:
            sb = []
            while i < len(bars) and bars[i]["t"] < s["start"]:
                i += 1
            j = i
            while j < len(bars) and bars[j]["t"] < s["end"]:
                sb.append(bars[j])
                j += 1
            i = j
            out.append((s, sb))
        return out

    def expected_bars(self, session):
        span = session["end"] - session["start"]
        # Yahoo reports 24h sessions ending at :59; round up
        return int(math.ceil(span / float(self.step) - 1e-6))


def _yahoo_url(symbol, interval, rng, host="query2"):
    q = urllib.parse.urlencode({"range": rng, "interval": interval, "includePrePost": "false",
                                "events": "div,split"})
    return "https://%s.finance.yahoo.com/v8/finance/chart/%s?%s" % (
        host, urllib.parse.quote(symbol, safe=""), q)


def parse_yahoo(doc, symbol=None, interval=None):
    ch = doc.get("chart", doc)
    if ch.get("error"):
        raise LookupError("Yahoo: %s" % ch["error"].get("description", ch["error"]))
    res = (ch.get("result") or [None])[0]
    if not res:
        raise LookupError("Yahoo no devolvió datos para %s" % symbol)
    meta = res.get("meta", {})
    ts = res.get("timestamp") or []
    q = ((res.get("indicators") or {}).get("quote") or [{}])[0]
    bars = []
    for i, t in enumerate(ts):
        o, h, l, c = (q.get(k, [None] * len(ts))[i] for k in ("open", "high", "low", "close"))
        v = (q.get("volume") or [None] * len(ts))[i]
        if None in (o, h, l, c):
            continue
        bars.append({"t": int(t), "o": float(o), "h": float(h), "l": float(l), "c": float(c),
                     "v": float(v or 0)})
    sessions = []
    tp = meta.get("tradingPeriods")
    if isinstance(tp, list):
        for day in tp:
            for s in (day if isinstance(day, list) else [day]):
                sessions.append({"start": int(s["start"]), "end": int(s["end"]),
                                 "gmtoffset": int(s.get("gmtoffset", meta.get("gmtoffset", 0)))})
    elif isinstance(tp, dict) and "regular" in tp:
        for day in tp["regular"]:
            for s in day:
                sessions.append({"start": int(s["start"]), "end": int(s["end"]),
                                 "gmtoffset": int(s.get("gmtoffset", 0))})
    sessions.sort(key=lambda s: s["start"])
    gran = meta.get("dataGranularity") or interval or "5m"
    return Series(symbol or meta.get("symbol"), gran, bars, meta, sessions, "yahoo")


def fetch_yahoo(symbol, interval="5m", rng="5d", offline=None):
    if offline:
        path = offline
        if os.path.isdir(offline):
            cands = [os.path.join(offline, "%s_%s.json" % (symbol, interval)),
                     os.path.join(offline, "%s.json" % symbol),
                     os.path.join(offline, "%s_%s.json.gz" % (symbol, interval))]
            path = next((c for c in cands if os.path.exists(c)), cands[0])
        doc = read_json(path)
        if doc is None:
            raise LookupError("No existe el archivo offline %s" % path)
        return parse_yahoo(doc, symbol, interval)
    last = None
    for host in ("query2", "query1"):
        try:
            raw = http_get(_yahoo_url(symbol, interval, rng, host),
                           headers={"User-Agent": "Mozilla/5.0 (" + UA + ")"})
            return parse_yahoo(json.loads(raw.decode("utf-8")), symbol, interval)
        except urllib.error.HTTPError as e:
            last = e
            if e.code == 404:
                try:
                    return parse_yahoo(json.loads(e.read().decode("utf-8")), symbol, interval)
                except Exception:
                    raise LookupError("Yahoo no conoce el símbolo %s" % symbol)
        except (urllib.error.URLError, OSError) as e:
            last = e
    raise LookupError("No pude bajar %s de Yahoo: %s" % (symbol, last))


BINANCE_INTERVAL = {"1m": "1m", "5m": "5m", "15m": "15m", "30m": "30m", "60m": "1h", "1h": "1h",
                    "1d": "1d", "1wk": "1w"}


def binance_symbol(symbol):
    s = symbol.upper().replace("-", "").replace("/", "")
    if s.endswith("USD") and not s.endswith(("USDT", "BUSD", "USDC")):
        s = s + "T"
    return s


def fetch_binance(symbol, interval="5m", days=5, offline=None, host="api.binance.com"):
    """Public klines (no key). 24/7, UTC days. Max 1000 bars a request."""
    bsym = binance_symbol(symbol)
    iv = BINANCE_INTERVAL.get(interval)
    if not iv:
        raise LookupError("Binance no tiene el intervalo %s" % interval)
    if offline:
        rows = read_json(offline)
    else:
        step = INTERVAL_SEC[interval]
        need = int(days * 86400 / step)
        end = int(time.time() * 1000)
        rows = []
        while need > 0:
            lim = min(1000, need)
            url = "https://%s/api/v3/klines?symbol=%s&interval=%s&limit=%d&endTime=%d" % (
                host, bsym, iv, lim, end)
            chunk = json.loads(http_get(url).decode("utf-8"))
            if not chunk:
                break
            rows = chunk + rows
            end = chunk[0][0] - 1
            need -= len(chunk)
            time.sleep(0.2)
    bars = [{"t": int(r[0]) // 1000, "o": float(r[1]), "h": float(r[2]), "l": float(r[3]),
             "c": float(r[4]), "v": float(r[5])} for r in rows]
    meta = {"symbol": bsym, "currency": "USDT", "instrumentType": "CRYPTOCURRENCY",
            "gmtoffset": 0, "exchangeName": "Binance",
            "regularMarketPrice": bars[-1]["c"] if bars else None}
    return Series(symbol, interval, bars, meta, [], "binance")


def fetch_raw(symbol, interval="5m", rng="5d", source=None, offline=None, config=None):
    """Bars from the configured source. 'auto': Binance for symbols written the
    Binance way (BTCUSDT), Yahoo for everything else."""
    source = source or (config or {}).get("data_source", "auto")
    if source == "auto":
        s = symbol.upper()
        source = "binance" if (s.endswith(("USDT", "USDC")) and "-" not in s) else "yahoo"
    if source == "binance":
        days = {"1d": 1, "5d": 5, "1mo": 30, "60d": 60, "3mo": 90, "6mo": 180, "1y": 365,
                "2y": 730}.get(rng, 5)
        return fetch_binance(symbol, interval, days, offline)
    return fetch_yahoo(symbol, interval, rng, offline)


def yahoo_spark(symbols, rng="3mo", interval="1d"):
    """Closes for up to 20 symbols per request."""
    out = {}
    for i in range(0, len(symbols), 20):
        chunk = symbols[i:i + 20]
        url = ("https://query1.finance.yahoo.com/v7/finance/spark?" +
               urllib.parse.urlencode({"symbols": ",".join(chunk), "range": rng,
                                       "interval": interval}))
        try:
            doc = json.loads(http_get(url, headers={"User-Agent": "Mozilla/5.0 (" + UA + ")"}).decode("utf-8"))
        except Exception:
            doc = {}
        for r in ((doc.get("spark") or {}).get("result") or []):
            resp = (r.get("response") or [None])[0]
            if resp:
                out[r["symbol"]] = resp
        time.sleep(0.3)
    return out


# --------------------------------------------------------------------------- #
# Indicators
# --------------------------------------------------------------------------- #

def sma(xs, n):
    if len(xs) < n:
        return None
    return sum(xs[-n:]) / float(n)


def ema_series(xs, n):
    if not xs:
        return []
    k = 2.0 / (n + 1)
    out = [xs[0]]
    for x in xs[1:]:
        out.append(x * k + out[-1] * (1 - k))
    return out


def rsi_series(closes, n=14):
    """Wilder RSI; None until n+1 closes."""
    out = [None] * len(closes)
    if len(closes) <= n:
        return out
    gains = losses = 0.0
    for i in range(1, n + 1):
        d = closes[i] - closes[i - 1]
        gains += max(d, 0)
        losses += max(-d, 0)
    ag, al = gains / n, losses / n
    out[n] = 100.0 if al == 0 else 100 - 100 / (1 + ag / al)
    for i in range(n + 1, len(closes)):
        d = closes[i] - closes[i - 1]
        ag = (ag * (n - 1) + max(d, 0)) / n
        al = (al * (n - 1) + max(-d, 0)) / n
        out[i] = 100.0 if al == 0 else 100 - 100 / (1 + ag / al)
    return out


def atr(bars, n=14):
    """Wilder ATR of the last bar. With fewer bars, the plain average."""
    if len(bars) < 2:
        return None
    trs = []
    for i in range(1, len(bars)):
        h, l, pc = bars[i]["h"], bars[i]["l"], bars[i - 1]["c"]
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    if len(trs) < n:
        return sum(trs) / len(trs)
    a = sum(trs[:n]) / n
    for tr in trs[n:]:
        a = (a * (n - 1) + tr) / n
    return a


# --------------------------------------------------------------------------- #
# Everything in US dollars
# --------------------------------------------------------------------------- #
# The pack shows every price and amount in USD. A series quoted in another
# currency is converted bar by bar before any skill sees it:
# - BYMA (ARS): the dollar species of the same ticker first (GGAL.BA ->
#   GGALD.BA, quoted in USD MEP on BYMA). If it has no data, the ARS bars are
#   divided by the MEP implied by GGAL (GGAL.BA / GGALD.BA), date by date.
# - Any other currency: Yahoo's USD<CUR>=X rate, date by date (GBp / 100).
# - Offline, or to fix a rate: config fx.manual {"ARS": 1480} = units per USD.

USD_LIKE = ("USD", "USDT", "USDC", "")


def _day(ts, off):
    return ts_local(ts, off).date()


def _rate_by_day(cur, config, offline=False):
    """{date: units of cur per USD}, plus the last rate and a note."""
    man = ((config or {}).get("fx") or {}).get("manual") or {}
    if cur in man:
        return {}, float(man[cur]), "%s %s por USD (manual)" % (man[cur], cur)
    if offline:
        raise LookupError("Sin tipo de cambio %s/USD offline: cargá fx.manual {\"%s\": N}" % (cur, cur))
    if cur == "ARS":
        a = fetch_yahoo("GGAL.BA", "1d", "5y")
        b = fetch_yahoo("GGALD.BA", "1d", "5y")
        bd = {_day(x["t"], b.offset): x["c"] for x in b.bars}
        rates = {}
        for x in a.bars:
            d = _day(x["t"], a.offset)
            if bd.get(d):
                rates[d] = x["c"] / bd[d]
        last = (a.last_price() / b.last_price()) if a.last_price() and b.last_price() else None
        return rates, last, "MEP implícito GGAL.BA / GGALD.BA"
    f = fetch_yahoo("USD%s=X" % cur, "1d", "5y")
    rates = {_day(x["t"], 0): x["c"] for x in f.bars}
    return rates, f.last_price(), "Yahoo USD%s=X" % cur


def convert_to_usd(s, config=None, offline=False):
    cur = (s.currency or "").upper() if s.currency != "GBp" else "GBp"
    if cur in USD_LIKE:
        return s
    scale = 1.0
    if cur in ("GBP", "GBp", "GBX"):
        scale = 100.0 if cur in ("GBp", "GBX") else 1.0
        cur = "GBP"
    if cur == "ILA":
        scale, cur = 100.0, "ILS"
    if cur == "ZAc":
        scale, cur = 100.0, "ZAR"
    rates, last, note = _rate_by_day(cur, config, offline)
    if not last and not rates:
        raise LookupError("Sin tipo de cambio %s/USD para %s." % (cur, s.symbol))
    days = sorted(rates)
    intraday = s.step < 86400
    out, prev = [], None
    import bisect
    for b in s.bars:
        if intraday or not days:
            r = last or rates[days[-1]]
        else:
            d = _day(b["t"], s.offset_at(b["t"]))
            i = bisect.bisect_right(days, d) - 1
            r = rates[days[i]] if i >= 0 else None
            if r is None:
                continue
        k = r * scale
        out.append({"t": b["t"], "o": b["o"] / k, "h": b["h"] / k, "l": b["l"] / k, "c": b["c"] / k, "v": b["v"]})
    meta = dict(s.meta)
    for key in ("regularMarketPrice", "chartPreviousClose", "previousClose"):
        if meta.get(key) and last:
            meta[key] = meta[key] / (last * scale)
    meta["currency"] = "USD"
    meta["usd_note"] = "convertido de %s a USD (%s)" % (cur, note)
    return Series(s.symbol, s.interval, out, meta, s.sessions, s.source)


def fetch(symbol, interval="5m", rng="5d", source=None, offline=None, config=None):
    """Bars in USD. On BYMA the dollar species (D) is used when it has data;
    any other currency is converted (see convert_to_usd)."""
    s = fetch_raw(symbol, interval, rng, source, offline, config)
    cur = (s.currency or "").upper()
    if cur in USD_LIKE:
        return s
    if cur == "ARS" and symbol.upper().endswith(".BA") and not offline:
        base = symbol.upper()[:-3]
        try:
            d = fetch_yahoo(base + "D.BA", interval, rng)
            if (d.currency or "").upper() == "USD" and len(d.bars) >= 0.6 * max(1, len(s.bars)):
                d.meta["usd_note"] = "especie D de BYMA (cotiza en USD MEP)"
                return d
        except LookupError:
            pass
    return convert_to_usd(s, config, bool(offline))


def multiplier(symbol, market_key, config):
    """Units of value per 1.0 of price. 1 for everything but futures."""
    m = (config.get("multipliers") or {}).get(symbol.upper())
    if m:
        return float(m)
    if market_key == "futures":
        return float(MULTIPLIERS[symbol.upper()]) if symbol.upper() in MULTIPLIERS else None
    return 1.0


def qty_step(preset, config, market_key):
    """Smallest quantity step: the lot, or for fractional assets the config's
    qty_step (default 0.0001 for crypto)."""
    lot = preset.get("lot")
    if lot:
        return float(lot)
    return float((config.get("qty_step") or {}).get(market_key, 0.0001))


def floor_step(x, step):
    n = math.floor(x / step + 1e-9)
    dec = max(0, -int(math.floor(math.log10(step)))) if step < 1 else 0
    return round(n * step, dec)


# --------------------------------------------------------------------------- #
# Clock
# --------------------------------------------------------------------------- #

def market_clock(series, preset, now_ts):
    """Open / closed for the symbol, from Yahoo's current trading period.
    Returns dict(status, session_start, session_end, offset, text)."""
    kind = preset.get("kind")
    if kind == "24x7":
        return {"status": "open", "text": "Abierto 24/7 (cripto no cierra).", "offset": 0}
    ctp = (series.meta.get("currentTradingPeriod") or {}).get("regular")
    if not ctp and series.sessions:
        ctp = series.sessions[-1]
    if not ctp:
        return {"status": "unknown", "text": "Sin horario informado por la fuente.",
                "offset": series.offset}
    st, en, off = int(ctp["start"]), int(ctp["end"]), int(ctp.get("gmtoffset", series.offset))
    if st <= now_ts < en:
        status = "open"
    elif now_ts < st:
        status = "pre"
    else:
        status = "closed"
    if kind == "24x5":
        wd = _dt.datetime.utcfromtimestamp(now_ts).weekday()
        status = "open" if status == "open" or wd < 5 else "closed"
    txt = {"open": "ABIERTO", "pre": "CERRADO (abre hoy)", "closed": "CERRADO"}[status]
    return {"status": status, "session_start": st, "session_end": en, "offset": off,
            "text": "%s. Sesión %s a %s hora local (UTC%+d)." % (
                txt, fmt_local(st, off, True), fmt_local(en, off), off // 3600)}


def die(msg, code=1):
    print(msg)
    sys.exit(code)


# --------------------------------------------------------------------------- #
# CLI helpers
# --------------------------------------------------------------------------- #

def add_common(p):
    p.add_argument("--market", help="forzar mercado (us, byma, crypto, forex, futures, b3, ...)")
    p.add_argument("--source", choices=["auto", "yahoo", "binance"], help="fuente de datos")
    p.add_argument("--offline", help="archivo o carpeta con JSON guardado de Yahoo/Binance")
    p.add_argument("--now", help="fijar el reloj, ISO en UTC o con zona: '2026-12-17 14:30Z'")
    p.add_argument("--json", action="store_true", help="salida JSON")
    return p


def yahoo_symbol(symbol, market_key, markets=None):
    """Accepts plain tickers for a forced market: GGAL --market byma -> GGAL.BA,
    BTC --market crypto -> BTC-USD, EURUSD --market forex -> EURUSD=X."""
    markets = markets or load_markets()
    s = symbol.upper().strip()
    if not market_key:
        return s
    suf = (markets.get(market_key) or {}).get("suffix", "")
    if market_key == "crypto" and (s.endswith(("USDT", "USDC")) or "-" in s):
        return s
    if suf and not s.endswith(suf.upper()):
        return s + suf
    return s


def load_symbol(symbol, args, interval="5m", rng="5d", config=None):
    """Fetch a symbol with the CLI flags. Returns (series, market_key, preset)."""
    markets = load_markets()
    sym = yahoo_symbol(symbol, getattr(args, "market", None), markets)
    s = fetch(sym, interval, rng, getattr(args, "source", None), getattr(args, "offline", None), config)
    k, p = market_of(sym, s.meta, markets, getattr(args, "market", None))
    return s, k, p


def today_session(series, preset, now_ts):
    """The session that contains now (or the latest one before now). For 24/7
    markets without sessions, the UTC day. Returns (session, bars_in_it)."""
    groups = series.by_session()
    best = None
    for sess, bars in groups:
        if sess["start"] <= now_ts:
            best = (sess, bars)
    return best or (None, [])
