#!/usr/bin/env python3
"""trader-risk: PASS or BLOCK for every proposed order, on any market.

  check.py                 # trader/orders.json -> trader/state/risk.json
  check.py --json
  check.py --no-write
  check.py --now "2026-12-17 15:00Z"

A BLOCK is final for that order. An exit (a sell that only reduces what you
hold) is checked for format and short selling only: getting out is never
blocked by a day limit.
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tm_core as T  # noqa: E402


def local_day(ts, cfg):
    off = cfg.get("day_offset_hours")
    off = int(off * 3600) if off is not None else time.localtime().tm_gmtoff
    return T.ts_local(ts, off).strftime("%Y-%m-%d")


def held(port, sym):
    for h in (port or {}).get("positions", []):
        if h.get("symbol") == sym:
            return float(h.get("qty") or 0), float(h.get("value_base") or 0)
    return 0.0, 0.0


def check_order(o, cfg, port, prices, journal_today, batch_seen, now_ts, markets, sim):
    block, warn = [], []
    sym = (o.get("symbol") or "").upper()
    side = o.get("side")
    qty = float(o.get("qty") or 0)
    if not sym or side not in ("buy", "sell") or qty <= 0:
        return ["formato: falta símbolo, lado buy/sell o cantidad > 0"], warn, False
    if o.get("type") not in ("market", "limit"):
        block.append("formato: tipo de orden %s (market o limit)" % o.get("type"))
    if o.get("type") == "limit" and not o.get("limit_price"):
        block.append("formato: orden límite sin precio límite")
    k = o.get("market") or T.market_of(sym, None, markets)[0]
    p = markets.get(k, {})
    have_qty, have_val = held(port, sym)
    is_exit = side == "sell" and qty <= have_qty + 1e-12
    if side == "sell" and not is_exit and not cfg.get("allow_short"):
        block.append("venta en corto: vendés %g y tenés %g (allow_short es false)" % (qty, have_qty))
    if p.get("leveraged") and not cfg.get("allow_leverage"):
        (warn if is_exit else block).append("apalancamiento: %s es un futuro; allow_leverage es false" % sym)
    if is_exit:
        return block, ["salida: solo se controla formato y corto"] + warn, True

    def entry_rule(msg):
        block.append(msg)

    allowed = cfg.get("markets_allowed") or []
    if allowed and k not in allowed:
        entry_rule("mercado: %s no está en markets_allowed %s" % (k, allowed))
    if sym in [b.upper() for b in cfg.get("blocked") or []]:
        entry_rule("bloqueado: %s está en tu lista 'blocked'" % sym)
    entry = float(o.get("limit_price") or o.get("entry_ref") or 0)
    fresh = (prices.get("prices") or {}).get(sym)
    as_of = prices.get("as_of")
    if o.get("type") == "market" and fresh:
        age = None
        try:
            age = now_ts - T.now_utc(as_of).timestamp()
        except Exception:  # noqa: BLE001
            pass
        if age is not None and age <= 15 * 60:
            if fresh > entry:
                entry = fresh
        else:
            warn.append("precio de trader/prices.json viejo (más de 15 min): no se usa")
    stop, target = o.get("stop"), o.get("target")
    mult = float(o.get("multiplier") or 1)
    fx = float(o.get("fx") or 1)
    fee = float(cfg.get("fees_pct") or 0) / 100.0
    if cfg.get("require_stop", True) and not stop:
        entry_rule("stop: no hay stop y require_stop es true")
    if stop and stop >= entry:
        entry_rule("stop: %s está en o sobre la entrada %s" % (T.price_str(stop), T.price_str(entry)))
    cost_base = qty * entry * mult * fx
    if stop and stop < entry:
        loss = qty * ((entry - stop) + (entry + stop) * fee) * mult * fx
        if loss > float(cfg["max_loss_per_trade"]) + 0.01:
            entry_rule("pérdida: %s %s en el stop supera tu máximo de %s" % (
                T.money(loss), "USD", T.money(cfg["max_loss_per_trade"])))
        if target and target > entry:
            rr = (target - entry) / (entry - stop)
            if rr + 1e-9 < float(cfg.get("min_reward_risk") or 0):
                entry_rule("reward:risk %.2f bajo tu mínimo %.2f" % (rr, cfg["min_reward_risk"]))
        elif target:
            entry_rule("objetivo en o bajo la entrada")
        day_loss = sum(float(j.get("max_loss_base") or 0) for j in journal_today if j.get("side") == "buy")
        if day_loss + loss > float(cfg["max_daily_loss"]) + 0.01:
            entry_rule("pérdida diaria: hoy ya arriesgaste %s; con esta, %s supera %s" % (
                T.money(day_loss), T.money(day_loss + loss), T.money(cfg["max_daily_loss"])))
    else:
        loss = None
    if cost_base < float(cfg["min_order"]):
        entry_rule("tamaño: %s bajo el mínimo %s" % (T.money(cost_base), T.money(cfg["min_order"])))
    if cost_base > float(cfg["max_order"]) * (1 + fee) + 0.01:
        entry_rule("tamaño: %s supera la orden máxima %s" % (T.money(cost_base), T.money(cfg["max_order"])))
    budget = float(cfg["budget"])
    if have_val + cost_base > budget * float(cfg["max_position_pct"]) / 100.0 + 0.01:
        entry_rule("posición: %s quedaría en %.1f%% del presupuesto (tope %s%%)" % (
            sym, (have_val + cost_base) / budget * 100, cfg["max_position_pct"]))
    if k == "crypto":
        cval = sum(float(h.get("value_base") or 0) for h in (port or {}).get("positions", [])
                   if h.get("market") == "crypto")
        if cval + cost_base > budget * float(cfg.get("max_crypto_pct", 100)) / 100.0 + 0.01:
            entry_rule("cripto: el total en cripto pasaría el %s%% del presupuesto" % cfg.get("max_crypto_pct"))
    cash = float((port or {}).get("cash_base", budget)) - batch_seen.get("_spent", 0.0)
    if cash - cost_base * (1 + fee) < budget * float(cfg["cash_buffer_pct"]) / 100.0 - 0.01:
        if cash - cost_base * (1 + fee) < 0 and not cfg.get("allow_margin"):
            entry_rule("efectivo: haría falta margen (allow_margin es false)")
        else:
            entry_rule("efectivo: dejaría menos del colchón de %s%%" % cfg["cash_buffer_pct"])
    entries_today = [j for j in journal_today if j.get("side") == "buy"]
    if len(entries_today) >= int(cfg.get("max_trades_per_day") or 99):
        entry_rule("trades: ya hiciste %d entradas hoy (máximo %s)" % (len(entries_today), cfg["max_trades_per_day"]))
    if len(journal_today) >= int(cfg.get("max_orders_per_day") or 99):
        entry_rule("órdenes: límite diario de %s alcanzado" % cfg["max_orders_per_day"])
    if (sym, side) in batch_seen or any(j.get("symbol") == sym and j.get("side") == side for j in entries_today):
        entry_rule("duplicada: ya hay una %s de %s hoy" % (side, sym))
    # window: intraday on session markets
    if o.get("style") == "intraday" and not T.is_24h(p) and not sim:
        try:
            s = T.fetch_yahoo(sym, "5m", "1d")
            clk = T.market_clock(s, p, now_ts)
            if clk["status"] != "open":
                entry_rule("ventana: el mercado está cerrado (%s)" % clk["text"])
            else:
                loc = T.ts_local(now_ts, clk["offset"])
                mm = loc.hour * 60 + loc.minute
                a_, b_ = cfg.get("no_entries_before") or p.get("entry_after"), cfg.get("no_entries_after") or p.get("entry_before")
                if a_ and mm < T.hm_to_min(a_):
                    entry_rule("ventana: antes de %s hora local" % a_)
                if b_ and mm > T.hm_to_min(b_):
                    entry_rule("ventana: después de %s hora local" % b_)
        except LookupError:
            warn.append("ventana: no pude leer el reloj del mercado")
        if o.get("plan_date") and o["plan_date"] != T.ts_local(now_ts, 0).strftime("%Y-%m-%d"):
            warn.append("el plan intradía es de otro día (%s)" % o["plan_date"])
    elif o.get("style") != "intraday" and not T.is_24h(p):
        warn.append("swing: si el mercado está cerrado, la orden es para la próxima rueda")
    if k == "forex":
        warn.append("forex: confirmá si tu cuenta opera con apalancamiento; este chequeo asume contado")
    if (o.get("currency") or "USD").upper() not in ("USD", "USDT", "USDC"):
        block.append("moneda: la orden está en %s; el paquete trabaja solo en USD" % o.get("currency"))
    if not block:
        batch_seen[(sym, side)] = True
        batch_seen["_spent"] = batch_seen.get("_spent", 0.0) + cost_base * (1 + fee)
    return block, warn, False


def main(argv=None):
    ap = argparse.ArgumentParser(description="Control de riesgo multimercado")
    ap.add_argument("--orders")
    ap.add_argument("--config")
    ap.add_argument("--now")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--no-write", action="store_true")
    a = ap.parse_args(argv)
    cfg = T.load_config(a.config)
    doc = T.read_json(a.orders or T.tpath("orders.json"))
    if not doc or not doc.get("orders"):
        T.die("No hay órdenes en trader/orders.json. Corré /trader-budget primero.")
    port = T.read_json(T.tpath("portfolio.json"), {}) or {}
    prices = T.read_json(T.tpath("prices.json"), {}) or {}
    journal = (T.read_json(T.tpath("state", "journal.json"), {}) or {}).get("entries", [])
    now_ts = int(T.now_utc(a.now).timestamp())
    today = local_day(now_ts, cfg)
    j_today = [j for j in journal if j.get("day") == today and j.get("status") == "cargada"]
    markets = T.load_markets()
    seen = {}
    out = []
    for i, o in enumerate(doc["orders"], 1):
        b, w, is_exit = check_order(o, cfg, port, prices, j_today, seen, now_ts, markets, bool(a.now))
        v = {"index": i, "symbol": o.get("symbol"), "side": o.get("side"), "qty": o.get("qty"),
             "fingerprint": o.get("fingerprint"), "verdict": "BLOCK" if b else "PASS",
             "reasons": b, "warnings": w, "exit": is_exit, "day": today,
             "at": T.now_utc(a.now).strftime("%Y-%m-%dT%H:%M:%SZ")}
        out.append(v)
    if not a.no_write:
        st = T.read_json(T.tpath("state", "risk.json"), {}) or {}
        hist = [x for x in st.get("verdicts", []) if x.get("day") == today]
        T.write_json(T.tpath("state", "risk.json"), {"day": today, "verdicts": hist + out})
    if a.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        if not cfg["_found"]:
            print("Aviso: sin trader/config.json, uso límites por defecto.")
        for v in out:
            print("%s  orden %d: %s %g %s" % (v["verdict"], v["index"], "COMPRA" if v["side"] == "buy" else "VENTA",
                                            float(v["qty"]), v["symbol"]))
            for r in v["reasons"]:
                print("   BLOQUEA  " + r)
            for w in v["warnings"]:
                print("   aviso    " + w)
        print("Un PASS es un control de reglas, no una recomendación.")
    return 0 if all(v["verdict"] == "PASS" for v in out) else 1


if __name__ == "__main__":
    sys.exit(main())
