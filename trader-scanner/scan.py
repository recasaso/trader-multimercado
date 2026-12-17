#!/usr/bin/env python3
"""trader-scanner: setups on any market Yahoo (or Binance) covers.

  scan.py universe --market byma             # -> trader/universe.txt (lista incluida)
  scan.py universe --market us --full        # ~6.000 acciones de EE.UU. (Nasdaq Trader)
  scan.py daily --market crypto              # setups diarios -> trader/watchlist.json
  scan.py daily --symbols GGAL.BA,YPFD.BA,AAPL.BA
  scan.py orb --market us                    # rupturas del rango de apertura de hoy
  scan.py orb --market crypto --anchor 00:00 # cripto: rango desde las 00:00 UTC (o la hora que elijas)
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tm_core as T  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))


def builtin_universes():
    return T.read_json(os.path.join(HERE, "universes.json"), {})


def cmd_universe(a):
    uni = builtin_universes()
    m = a.market or "us"
    syms = []
    if m == "us" and a.full:
        syms = us_full()
    else:
        if m not in uni:
            T.die("No hay lista incluida para '%s'. Listas: %s. O pasá --symbols." % (m, ", ".join(sorted(uni))))
        syms = list(uni[m]["symbols"])
    path = T.tpath("universe.txt")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        for s in syms:
            fh.write(s + "\n")
    print("Universo %s: %d símbolos -> %s" % (m, len(syms), path))
    return 0


def us_full():
    out = []
    for f in ("nasdaqlisted.txt", "otherlisted.txt"):
        raw = T.http_get("https://www.nasdaqtrader.com/dynamic/SymDir/" + f).decode("utf-8", "replace")
        lines = raw.splitlines()
        head = lines[0].split("|")
        for ln in lines[1:]:
            parts = ln.split("|")
            if len(parts) != len(head):
                continue
            row = dict(zip(head, parts))
            sym = row.get("Symbol") or row.get("ACT Symbol") or ""
            name = (row.get("Security Name") or "").lower()
            if row.get("Test Issue") == "Y" or row.get("ETF") == "Y":
                continue
            if not sym.isalpha() or len(sym) > 5:
                continue
            if any(w in name for w in ("warrant", "right", "unit", "preferred", "notes", "debenture", "%")):
                continue
            out.append(sym)
    return sorted(set(out))


def resolve_symbols(a):
    if a.symbols:
        ms = T.load_markets()
        return [T.yahoo_symbol(s, a.market, ms) for s in a.symbols.split(",") if s.strip()]
    if a.watchlist:
        wl = T.read_json(a.watchlist, {})
        return [h["symbol"] for h in wl.get("hits", [])]
    path = T.tpath("universe.txt")
    if os.path.exists(path) and not a.market:
        with open(path, encoding="utf-8") as fh:
            return [ln.split("|")[0].strip() for ln in fh if ln.strip()]
    uni = builtin_universes()
    m = a.market or "us"
    if m in uni:
        return list(uni[m]["symbols"])
    T.die("Sin símbolos: pasá --symbols, --market con lista incluida o corré 'universe'.")


def daily_setups(bars):
    """Setups on daily bars (highs and lows included)."""
    closes = [b["c"] for b in bars]
    hits = []
    if len(closes) < 30:
        return hits, {}
    last = bars[-1]
    prev20 = bars[-21:-1]
    hi20 = max(b["h"] for b in prev20)
    if last["c"] > hi20:
        hits.append(("breakout_20d", "cerró en %s sobre el máximo de 20 ruedas %s" % (
            T.price_str(last["c"]), T.price_str(hi20)), hi20))
    if len(closes) >= 16:
        pole = closes[-6] / closes[-16] - 1
        flag = closes[-5:]
        rng = max(flag) / min(flag) - 1
        if pole > 0.10 and rng < 0.05:
            hits.append(("bull_flag", "subió %.1f%% en 10 ruedas y consolida en un rango de %.1f%%" % (
                pole * 100, rng * 100), max(b["h"] for b in bars[-5:])))
    ma20_prev = sum(closes[-21:-1]) / 20
    ma20 = sum(closes[-20:]) / 20
    if closes[-2] < ma20_prev and closes[-1] > ma20:
        hits.append(("reclaim_ma20", "recuperó la media de 20 (%s)" % T.price_str(ma20), last["h"]))
    rs = T.rsi_series(closes, 14)
    if rs[-1] is not None and rs[-1] < 30:
        hits.append(("oversold", "RSI 14 = %.1f" % rs[-1], None))
    if rs[-2] is not None and rs[-2] < 30 and closes[-1] > closes[-2]:
        hits.append(("oversold_bounce", "RSI 14 ayer %.1f y hoy cerró arriba" % rs[-2], last["h"]))
    ctx = {"close": last["c"], "rsi14": round(rs[-1], 1) if rs[-1] is not None else None,
           "sma50": T.sma(closes, 50), "sma200": T.sma(closes, 200),
           "atr14": T.atr(bars[-60:], 14)}
    trend = []
    if ctx["sma50"]:
        trend.append("sobre SMA50" if last["c"] > ctx["sma50"] else "bajo SMA50")
    if ctx["sma200"]:
        trend.append("sobre SMA200" if last["c"] > ctx["sma200"] else "bajo SMA200")
    ctx["trend"] = ", ".join(trend)
    return hits, ctx


def cmd_daily(a):
    cfg = T.load_config()
    syms = resolve_symbols(a)
    now_ts = int(T.now_utc(a.now).timestamp())
    out, failed = [], []
    for i, sym in enumerate(syms[: a.limit or None]):
        try:
            s = T.fetch(sym, "1d", "1y", a.source, a.offline, cfg)
        except Exception as e:  # noqa: BLE001
            failed.append({"symbol": sym, "error": str(e)[:120]})
            continue
        k, p = T.market_of(sym, s.meta, None, a.market)
        bars = s.closed_bars(now_ts) if T.is_24h(p) else s.bars
        # a session market's daily bar during the session is still forming
        if not T.is_24h(p) and bars:
            clk = T.market_clock(s, p, now_ts)
            if clk.get("status") == "open" and bars[-1]["t"] >= clk.get("session_start", 0) - 86400 + 1:
                last_day = T.ts_local(bars[-1]["t"], s.offset).date()
                if last_day == T.ts_local(now_ts, s.offset).date():
                    bars = bars[:-1]
        if not bars:
            failed.append({"symbol": sym, "error": "sin barras"})
            continue
        value = bars[-1]["c"] * bars[-1]["v"]
        if bars[-1]["c"] < a.min_price or value < a.min_value:
            continue
        hits, ctx = daily_setups(bars)
        for name, why, level in hits:
            if a.setup and name not in a.setup.split(","):
                continue
            out.append({"symbol": s.symbol, "market": k, "currency": "USD", "setup": name,
                        "why": why, "level": level, "close": ctx.get("close"),
                        "trend": ctx.get("trend"), "rsi14": ctx.get("rsi14"),
                        "atr14": ctx.get("atr14"), "traded_value": value,
                        "date": T.ts_local(bars[-1]["t"], s.offset).strftime("%Y-%m-%d")})
        if not a.offline and i < len(syms) - 1:
            time.sleep(0.25)
    out.sort(key=lambda h: -h["traded_value"])
    return finish(a, "daily", syms, out, failed)


def cmd_orb(a):
    cfg = T.load_config()
    syms = resolve_symbols(a)
    now_ts = int(T.now_utc(a.now).timestamp())
    out, failed = [], []
    for i, sym in enumerate(syms[: a.limit or None]):
        try:
            s = T.fetch(sym, a.interval, "5d", a.source, a.offline, cfg)
        except Exception as e:  # noqa: BLE001
            failed.append({"symbol": sym, "error": str(e)[:120]})
            continue
        k, p = T.market_of(sym, s.meta, None, a.market)
        r = orb_today(s, p, now_ts, a.or_minutes or p.get("or_minutes", 15), a.anchor)
        if r.get("error"):
            failed.append({"symbol": sym, "error": r["error"]})
        elif r.get("triggered"):
            r.update({"symbol": s.symbol, "market": k, "currency": "USD", "setup": "orb",
                      "level": r["or_high"]})
            out.append(r)
        if not a.offline and i < len(syms) - 1:
            time.sleep(0.25)
    out.sort(key=lambda h: h["pct_over"], reverse=True)
    return finish(a, "orb", syms, out, failed)


def orb_today(s, preset, now_ts, or_minutes, anchor=None):
    """Opening range of the current session and the first closed bar that
    CLOSES above its high. 24h markets: the range starts at --anchor (local
    UTC time, default 00:00)."""
    if anchor or T.is_24h(preset):
        h, m = (anchor or "00:00").split(":")
        d = T.ts_local(now_ts, 0)
        start = int(T._dt.datetime(d.year, d.month, d.day, int(h), int(m),
                                   tzinfo=T._dt.timezone.utc).timestamp())
        if start > now_ts:
            start -= 86400
        bars = [b for b in s.bars if b["t"] >= start]
        sess = {"start": start, "end": start + 86400, "gmtoffset": 0}
    else:
        sess, bars = T.today_session(s, preset, now_ts)
        if not sess:
            return {"error": "sin sesión"}
        if now_ts >= sess["end"] + 3600 * 12:
            return {"error": "la última sesión no es de hoy"}
    bars = [b for b in bars if b["t"] + s.step <= now_ts + 1]
    n_or = max(1, int(or_minutes * 60 // s.step))
    if len(bars) < n_or:
        return {"error": "el rango de apertura todavía se está formando"}
    rng = bars[:n_or]
    hi, lo = max(b["h"] for b in rng), min(b["l"] for b in rng)
    off = sess.get("gmtoffset", 0)
    for idx, b in enumerate(bars[n_or:], start=n_or):
        if b["c"] > hi:
            return {"triggered": True, "or_high": hi, "or_low": lo, "price": b["c"],
                    "time": T.fmt_local(b["t"] + s.step, off), "bar": idx,
                    "pct_over": (b["c"] / hi - 1) * 100,
                    "why": "cerró %s sobre el rango %s-%s a las %s" % (
                        T.price_str(b["c"]), T.price_str(lo), T.price_str(hi),
                        T.fmt_local(b["t"] + s.step, off))}
    return {"triggered": False, "or_high": hi, "or_low": lo}


def finish(a, mode, syms, hits, failed):
    doc = {"mode": mode, "as_of": T.now_utc(a.now).strftime("%Y-%m-%dT%H:%MZ"),
           "market": a.market, "scanned": len(syms), "failed": failed, "hits": hits}
    if not a.no_write:
        T.write_json(T.tpath("watchlist.json"), doc)
    if a.json:
        print(json.dumps(doc, ensure_ascii=False, indent=2, default=str))
        return 0 if hits else 1
    print("Escaneo %s: %d símbolos, %d hits, %d sin datos." % (mode, len(syms), len(hits), len(failed)))
    for h in hits[: a.show]:
        print("  %-12s %-16s %s%s" % (h["symbol"], h["setup"], h["why"],
                                     ("  [" + h["trend"] + "]") if h.get("trend") else ""))
    if failed and a.show_failed:
        for f in failed:
            print("  sin datos: %s (%s)" % (f["symbol"], f["error"]))
    if not a.no_write:
        print("-> %s" % T.tpath("watchlist.json"))
    print("Un hit es un gráfico que cumple una regla, no una recomendación de compra.")
    return 0 if hits else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description="Escáner multimercado")
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = T.add_common(sp.add_parser("universe"))
    p.add_argument("--full", action="store_true")
    for name in ("daily", "orb"):
        p = T.add_common(sp.add_parser(name))
        p.add_argument("--symbols")
        p.add_argument("--watchlist")
        p.add_argument("--limit", type=int, default=0)
        p.add_argument("--min-price", type=float, default=0)
        p.add_argument("--min-value", type=float, default=0,
                       help="valor operado mínimo (precio x volumen) en la moneda del activo")
        p.add_argument("--setup", help="filtrar: breakout_20d,bull_flag,reclaim_ma20,oversold,oversold_bounce")
        p.add_argument("--no-write", action="store_true")
        p.add_argument("--show", type=int, default=25)
        p.add_argument("--show-failed", action="store_true")
        if name == "orb":
            p.add_argument("--interval", default="5m")
            p.add_argument("--or-minutes", type=int)
            p.add_argument("--anchor", help="hora UTC de inicio del rango en mercados 24h, ej 00:00")
    a = ap.parse_args(argv)
    return {"universe": cmd_universe, "daily": cmd_daily, "orb": cmd_orb}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
