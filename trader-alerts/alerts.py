#!/usr/bin/env python3
"""trader-alerts: price and clock alerts on any market. An alert is a fact,
never an order.

  alerts.py clock GGAL.BA                       # abierto o cerrado, sesión de hoy
  alerts.py add --from-plan                     # stop, objetivo y "cerrar antes" del plan
  alerts.py add --symbol BTC-USD --below 43650
  alerts.py add --symbol AAPL --above 330
  alerts.py add --symbol YPFD.BA --pct 4        # se mueve 4% contra el cierre anterior
  alerts.py add --symbol GGAL.BA --opening-bell # suena cuando abre BYMA
  alerts.py add --symbol AAPL --at 15:55 --label "cerrar"   # hora local del mercado
  alerts.py check                               # exit 0 = algo sonó
  alerts.py quote GGAL.BA BTC-USD --write       # -> trader/prices.json
  alerts.py quote --holdings --write
  alerts.py list | reset ID
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tm_core as T  # noqa: E402

RULES = T.tpath("alerts.json")
STATE = T.tpath("state", "alerts.json")


def load_rules():
    return T.read_json(RULES, {"rules": []}) or {"rules": []}


def save_rules(d):
    T.write_json(RULES, d)


def add_rule(d, r):
    d["rules"] = [x for x in d["rules"] if x["id"] != r["id"]] + [r]
    return r


def cmd_add(a):
    d = load_rules()
    added = []
    if a.from_plan:
        plan = T.read_json(T.tpath("plan.json"))
        if not plan:
            T.die("No hay trader/plan.json.")
        sym = plan["symbol"]
        base = sym.lower().replace("=", "").replace("^", "")
        day = plan.get("date") if plan.get("style") == "intraday" else None
        added.append(add_rule(d, {"id": base + "-plan-stop", "symbol": sym, "type": "stop", "price": plan["stop"], "date": day}))
        added.append(add_rule(d, {"id": base + "-plan-target", "symbol": sym, "type": "target", "price": plan["target"], "date": day}))
        if plan.get("flat_by"):
            added.append(add_rule(d, {"id": base + "-flat-by", "symbol": sym, "type": "time", "at": plan["flat_by"],
                                      "label": "cerrar antes del final", "date": day}))
    else:
        if not a.symbol:
            T.die("Falta --symbol (o --from-plan).")
        sym = T.yahoo_symbol(a.symbol, a.market)
        base = sym.lower().replace("=", "").replace("^", "")
        for typ, val in (("above", a.above), ("below", a.below), ("stop", a.stop), ("target", a.target)):
            if val is not None:
                added.append(add_rule(d, {"id": "%s-%s-%s" % (base, typ, ("%g" % val)), "symbol": sym, "type": typ,
                                          "price": val, "rearm": a.rearm}))
        if a.pct is not None:
            added.append(add_rule(d, {"id": "%s-pct-%g" % (base, a.pct), "symbol": sym, "type": "pct_move",
                                      "pct": a.pct, "direction": a.direction}))
        if a.at:
            added.append(add_rule(d, {"id": "%s-at-%s" % (base, a.at.replace(":", "")), "symbol": sym, "type": "time",
                                      "at": a.at, "label": a.label or "hora"}))
        if a.opening_bell:
            added.append(add_rule(d, {"id": base + "-bell", "symbol": sym, "type": "opening_bell"}))
    if not added:
        T.die("No se agregó nada: elegí --above, --below, --stop, --target, --pct, --at u --opening-bell.")
    save_rules(d)
    for r in added:
        print("Alerta %s: %s %s %s%s" % (r["id"], r["symbol"], r["type"],
                                         T.price_str(r["price"]) if r.get("price") is not None else (r.get("at") or ("%g%%" % r["pct"] if r.get("pct") else "")),
                                         (" (solo el " + r["date"] + ")") if r.get("date") else ""))
    return 0


def fetch_one(sym, a):
    s = T.fetch(sym, "5m", "1d", getattr(a, "source", None), getattr(a, "offline", None))
    return s


def cmd_check(a):
    d = load_rules()
    st = T.read_json(STATE, {"rang": {}}) or {"rang": {}}
    now_ts = int(T.now_utc(a.now).timestamp())
    rules = d["rules"]
    syms = sorted({r["symbol"] for r in rules})
    if not syms:
        T.die("No hay alertas. Agregá con 'add'.")
    data, rang, watched = {}, [], 0
    markets = T.load_markets()
    for sym in syms:
        try:
            data[sym] = fetch_one(sym, a)
        except Exception as e:  # noqa: BLE001
            print("%s: sin cotización (%s)" % (sym, str(e)[:80]))
        if not a.offline:
            time.sleep(0.4)
    for r in rules:
        s = data.get(r["symbol"])
        if not s:
            continue
        k, p = T.market_of(r["symbol"], s.meta, markets)
        off = s.offset
        loc_day = T.ts_local(now_ts, off).strftime("%Y-%m-%d")
        if r.get("date") and r["date"] != loc_day:
            continue
        watched += 1
        price = s.last_price()
        prev = s.meta.get("chartPreviousClose") or s.meta.get("previousClose")
        key = r["id"]
        once_day = r["type"] in ("time", "opening_bell", "pct_move")
        tag = key + ("@" + loc_day if once_day else "")
        if tag in st["rang"]:
            if r.get("rearm") and r["type"] in ("above", "target") and price < r["price"]:
                st["rang"].pop(tag)
            elif r.get("rearm") and r["type"] in ("below", "stop") and price > r["price"]:
                st["rang"].pop(tag)
            continue
        msg = None
        if r["type"] in ("above", "target") and price is not None and price >= r["price"]:
            msg = "%s %s tocó %s (objetivo/arriba de %s)" % (r["symbol"], T.price_str(price), r["type"], T.price_str(r["price"]))
        elif r["type"] in ("below", "stop") and price is not None and price <= r["price"]:
            msg = "%s %s tocó %s (en o bajo %s)" % (r["symbol"], T.price_str(price), r["type"], T.price_str(r["price"]))
        elif r["type"] == "pct_move" and price and prev:
            ch = (price / prev - 1) * 100
            ok = abs(ch) >= r["pct"] and (r.get("direction") in (None, "any") or
                                          (r["direction"] == "up" and ch > 0) or (r["direction"] == "down" and ch < 0))
            if ok:
                msg = "%s se mueve %+.2f%% contra el cierre anterior (%s)" % (r["symbol"], ch, T.price_str(prev))
        elif r["type"] == "time":
            clk = T.market_clock(s, p, now_ts)
            if clk["status"] == "open" or T.is_24h(p):
                loc = T.ts_local(now_ts, off)
                if loc.hour * 60 + loc.minute >= T.hm_to_min(r["at"]):
                    msg = "%s: son las %s hora local (%s). %s" % (r["symbol"], loc.strftime("%H:%M"), r["at"], r.get("label", ""))
        elif r["type"] == "opening_bell":
            clk = T.market_clock(s, p, now_ts)
            if clk["status"] == "open" and not T.is_24h(p):
                msg = "%s: abrió el mercado (%s)." % (r["symbol"], p.get("name"))
        if msg:
            st["rang"][tag] = T.now_utc(a.now).strftime("%Y-%m-%dT%H:%M:%SZ")
            rang.append(msg)
    T.write_json(STATE, st)
    if rang:
        for m in rang:
            print("ALERTA " + m)
        print("Una alerta informa; no compra ni vende nada. Las cotizaciones gratis tienen demora.")
        return 0
    quotes = ", ".join("%s %s" % (k2, T.price_str(v.last_price())) for k2, v in data.items())
    print("Nada sonó. %d regla(s) vigiladas. %s" % (watched, quotes))
    return 1


def cmd_quote(a):
    syms = list(a.symbols or [])
    if a.holdings:
        port = T.read_json(T.tpath("portfolio.json"), {}) or {}
        syms += [p["symbol"] for p in port.get("positions", [])]
        plan = T.read_json(T.tpath("plan.json"), {}) or {}
        if plan.get("symbol"):
            syms.append(plan["symbol"])
    syms = [T.yahoo_symbol(s, a.market) for s in dict.fromkeys(syms)]
    if not syms:
        T.die("Sin símbolos.")
    prices, out = {}, []
    for s_ in syms:
        try:
            s = fetch_one(s_, a)
            prices[s.symbol] = s.last_price()
            t = s.meta.get("regularMarketTime")
            out.append("%s %s USD (%s)" % (s.symbol, T.price_str(prices[s.symbol]),
                                          T.fmt_local(t, s.offset, True) + " local" if t else "sin hora"))
        except Exception as e:  # noqa: BLE001
            out.append("%s: sin dato (%s)" % (s_, str(e)[:60]))
    for ln in out:
        print(ln)
    if a.write:
        cur = T.read_json(T.tpath("prices.json"), {}) or {}
        cur.setdefault("prices", {}).update(prices)
        cur["as_of"] = T.now_utc(a.now).strftime("%Y-%m-%dT%H:%M:%SZ")
        T.write_json(T.tpath("prices.json"), cur)
        print("-> %s" % T.tpath("prices.json"))
    print("Cotizaciones gratuitas y con demora: sirven para alertas y tamaños, no para el precio exacto de ejecución.")
    return 0


def cmd_clock(a):
    s, k, p = T.load_symbol(a.symbol, a, "5m", "1d")
    print("%s (%s): %s" % (s.symbol, p.get("name"), T.market_clock(s, p, int(T.now_utc(a.now).timestamp()))["text"]))
    return 0


def cmd_list(a):
    for r in load_rules()["rules"]:
        print(json.dumps(r, ensure_ascii=False))
    return 0


def cmd_reset(a):
    st = T.read_json(STATE, {"rang": {}}) or {"rang": {}}
    st["rang"] = {k: v for k, v in st["rang"].items() if not k.startswith(a.id)}
    T.write_json(STATE, st)
    print("Rearmada: %s" % a.id)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Alertas multimercado")
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = T.add_common(sp.add_parser("add"))
    p.add_argument("--from-plan", action="store_true")
    p.add_argument("--symbol")
    for f in ("above", "below", "stop", "target", "pct"):
        p.add_argument("--" + f, type=float)
    p.add_argument("--direction", choices=["up", "down", "any"])
    p.add_argument("--at")
    p.add_argument("--label")
    p.add_argument("--opening-bell", action="store_true")
    p.add_argument("--rearm", action="store_true")
    T.add_common(sp.add_parser("check"))
    p = T.add_common(sp.add_parser("quote"))
    p.add_argument("symbols", nargs="*")
    p.add_argument("--holdings", action="store_true")
    p.add_argument("--write", action="store_true")
    p = T.add_common(sp.add_parser("clock"))
    p.add_argument("symbol")
    sp.add_parser("list")
    p = sp.add_parser("reset")
    p.add_argument("id")
    a = ap.parse_args(argv)
    return {"add": cmd_add, "check": cmd_check, "quote": cmd_quote, "clock": cmd_clock,
            "list": cmd_list, "reset": cmd_reset}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
