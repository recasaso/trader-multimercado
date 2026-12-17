#!/usr/bin/env python3
"""trader-entry: the bar that confirms a setup, on any market.

  entry.py check GGAL.BA                       # rango de apertura (30 min en BYMA), velas de 5m
  entry.py check BTC-USD --anchor 00:00        # cripto: rango desde las 00:00 UTC
  entry.py check AAPL --setup level --level 330
  entry.py check ETH-USD --setup breakout --lookback 20 --interval 1h
  entry.py check YPFD.BA --setup breakout --interval 1d       # swing: cierre diario sobre máximo de 20
  entry.py watch TSLA --until 15:30            # vela por vela hasta que dispare o venza
  entry.py watchlist                           # todos los hits de trader/watchlist.json

Only CLOSED bars count. A wick above the level is not an entry.
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tm_core as T  # noqa: E402


def range_for(interval):
    return {"1m": "5d", "2m": "5d", "5m": "5d", "15m": "1mo", "30m": "1mo", "60m": "3mo",
            "1h": "3mo", "1d": "1y", "1wk": "5y"}.get(interval, "5d")


def evaluate(s, k, p, a, cfg, now_ts):
    """Return the status dict for one symbol at now_ts."""
    off = s.offset
    res = {"symbol": s.symbol, "market": k, "currency": "USD",
           "interval": a.interval, "setup": a.setup, "tick": p.get("tick"),
           "lot": p.get("lot"), "kind": p.get("kind")}
    intraday = s.step < 86400
    if a.setup == "orb":
        if not intraday:
            return dict(res, status="error", message="El rango de apertura necesita velas intradía (1m-1h).")
        if T.is_24h(p) or a.anchor:
            h, m = (a.anchor or "00:00").split(":")
            d = T.ts_local(now_ts, 0)
            start = int(T._dt.datetime(d.year, d.month, d.day, int(h), int(m),
                                       tzinfo=T._dt.timezone.utc).timestamp())
            if start > now_ts:
                start -= 86400
            sess = {"start": start, "end": start + 86400, "gmtoffset": 0}
            bars = [b for b in s.bars if start <= b["t"] < start + 86400]
        else:
            sess, bars = T.today_session(s, p, now_ts)
            if not sess or now_ts >= sess["end"] + 6 * 3600:
                clk = T.market_clock(s, p, now_ts)
                return dict(res, status="closed", message="Mercado cerrado. " + clk.get("text", ""))
            if now_ts < sess["start"]:
                return dict(res, status="closed", message="Todavía no abrió.")
        off = sess.get("gmtoffset", off)
        closed = [b for b in bars if b["t"] + s.step <= now_ts + 1]
        or_min = a.or_minutes or p.get("or_minutes", 15)
        n_or = max(1, int(or_min * 60 // s.step))
        if len(closed) < n_or:
            return dict(res, status="forming", message="El rango de apertura (%d min) se está formando." % or_min)
        rng = closed[:n_or]
        level = max(b["h"] for b in rng)
        res.update(or_high=level, or_low=min(b["l"] for b in rng), session_start=sess["start"],
                   session_end=sess["end"], offset=off)
        after = closed[n_or:]
        base_vol = sum(b["v"] for b in rng) / len(rng) if rng else 0
    else:
        closed = s.closed_bars(now_ts)
        if not intraday and not T.is_24h(p):
            # today's daily bar is final only after the close
            clk = T.market_clock(s, p, now_ts)
            if clk.get("status") in ("open", "pre") and closed:
                if T.ts_local(closed[-1]["t"], off).date() == T.ts_local(now_ts, off).date():
                    closed = closed[:-1]
        if len(closed) < (a.lookback + 2):
            return dict(res, status="error", message="Pocas velas para el setup.")
        if a.setup == "level":
            if a.level is None:
                return dict(res, status="error", message="El setup 'level' necesita --level PRECIO.")
            level = a.level
            after = closed[-1:]
        else:  # breakout: close above the highest high of the previous N bars
            prev = closed[-(a.lookback + 1):-1]
            level = max(b["h"] for b in prev)
            after = closed[-1:]
            res["lookback"] = a.lookback
        base_vol = sum(b["v"] for b in closed[-21:-1]) / 20.0
    res["level"] = level
    # entry window (session markets, intraday only)
    win_after = cfg.get("no_entries_before") or p.get("entry_after")
    win_before = a.until or cfg.get("no_entries_after") or p.get("entry_before")
    for b in after:
        if b["c"] > level:
            if a.min_volume_x and base_vol and b["v"] < a.min_volume_x * base_vol:
                continue
            t_close = b["t"] + s.step
            res.update(status="triggered", price=b["c"], bar_time=b["t"], time=T.fmt_local(t_close, off, True),
                       offset=off, date=T.fmt_local(b["t"], off, True)[:10],
                       message="DISPARÓ: la vela de %s cerró en %s sobre %s (%+.2f%%)." % (
                           T.fmt_local(b["t"], off), T.price_str(b["c"]), T.price_str(level),
                           (b["c"] / level - 1) * 100))
            if intraday and not T.is_24h(p) and win_before and win_after:
                mins = T.ts_local(t_close, off)
                mm = mins.hour * 60 + mins.minute
                if mm > T.hm_to_min(win_before):
                    res.update(status="expired", message="Disparó a las %s, fuera de la ventana (hasta %s)." % (
                        T.fmt_local(t_close, off), win_before))
            if now_ts - t_close > 2 * s.step and res["status"] == "triggered":
                res["message"] += " Ojo: la señal tiene más de una vela; una entrada tarde es otro trade."
            return res
    last = (after or closed)[-1]
    if intraday and not T.is_24h(p) and win_before:
        loc = T.ts_local(now_ts, off)
        if loc.hour * 60 + loc.minute > T.hm_to_min(win_before):
            return dict(res, status="expired", price=last["c"],
                        message="Venció: pasó la hora límite de entrada (%s) sin disparo." % win_before)
    return dict(res, status="waiting", price=last["c"],
                message="ESPERANDO: último cierre %s, %s bajo el nivel %s (%.2f%%)." % (
                    T.price_str(last["c"]), T.price_str(level - last["c"]), T.price_str(level),
                    (last["c"] / level - 1) * 100))


def run_check(sym, a, write=False):
    cfg = T.load_config()
    s, k, p = T.load_symbol(sym, a, a.interval, range_for(a.interval), cfg)
    now_ts = int(T.now_utc(a.now).timestamp())
    r = evaluate(s, k, p, a, cfg, now_ts)
    if write and r["status"] in ("triggered", "waiting"):
        T.write_json(T.tpath("entry.json"), r)
    return r


def show(r, a):
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        print("%s (%s, %s): %s" % (r["symbol"], r["market"], r.get("setup"), r["message"]))
        if r.get("or_high"):
            print("  Rango de apertura %s - %s" % (T.price_str(r["or_low"]), T.price_str(r["or_high"])))
        if r["status"] == "triggered":
            print("  Nada fue comprado. Siguiente paso: /trader-exit para fijar stop y objetivo.")


def cmd_check(a):
    r = run_check(a.symbol, a, a.write)
    show(r, a)
    return 0 if r["status"] == "triggered" else 1


def cmd_watch(a):
    cfg = T.load_config()
    s, k, p = T.load_symbol(a.symbol, a, a.interval, range_for(a.interval), cfg)
    sim = bool(a.now or a.offline)
    now_ts = int(T.now_utc(a.now).timestamp())
    for _ in range(a.max_bars):
        if not sim:
            s, k, p = T.load_symbol(a.symbol, a, a.interval, range_for(a.interval), cfg)
            now_ts = int(time.time())
        r = evaluate(s, k, p, a, cfg, now_ts)
        print("%s  %s" % (T.fmt_local(now_ts, r.get("offset", s.offset)), r["message"]))
        if r["status"] == "triggered":
            T.write_json(T.tpath("entry.json"), r)
            return 0
        if r["status"] in ("expired", "error") or (r["status"] == "closed" and not sim):
            return 1
        if sim:
            now_ts += s.step
            if s.bars and now_ts > s.bars[-1]["t"] + 2 * s.step:
                print("Fin de los datos.")
                return 1
        else:
            nxt = (now_ts // s.step + 1) * s.step + 20
            time.sleep(max(5, nxt - time.time()))
    return 1


def cmd_watchlist(a):
    wl = T.read_json(T.tpath("watchlist.json"), {})
    hits = wl.get("hits") or []
    if not hits:
        T.die("trader/watchlist.json no tiene hits. Corré /trader-scanner primero.")
    rc = 1
    for h in hits[: a.limit]:
        try:
            if h.get("setup") not in ("orb",) and h.get("level"):
                a.setup, a.level = "level", h["level"]
            r = run_check(h["symbol"], a)
            show(r, a)
            rc = 0 if r["status"] == "triggered" else rc
        except LookupError as e:
            print("%s: %s" % (h["symbol"], e))
    return rc


def main(argv=None):
    ap = argparse.ArgumentParser(description="Gatillo de entrada multimercado")
    sp = ap.add_subparsers(dest="cmd", required=True)
    for name in ("check", "watch", "watchlist"):
        p = T.add_common(sp.add_parser(name))
        if name != "watchlist":
            p.add_argument("symbol")
        p.add_argument("--setup", choices=["orb", "level", "breakout"], default="orb")
        p.add_argument("--level", type=float)
        p.add_argument("--lookback", type=int, default=20)
        p.add_argument("--interval", default="5m")
        p.add_argument("--or-minutes", type=int)
        p.add_argument("--anchor", help="inicio del rango en mercados 24h (hora UTC)")
        p.add_argument("--min-volume-x", type=float, default=0)
        p.add_argument("--until", help="hora local límite de entrada, ej 15:30")
        p.add_argument("--write", action="store_true")
        p.add_argument("--max-bars", type=int, default=400)
        p.add_argument("--limit", type=int, default=20)
    a = ap.parse_args(argv)
    try:
        return {"check": cmd_check, "watch": cmd_watch, "watchlist": cmd_watchlist}[a.cmd](a)
    except LookupError as e:
        print(str(e))
        return 1


if __name__ == "__main__":
    sys.exit(main())
