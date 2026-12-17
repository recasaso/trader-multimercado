#!/usr/bin/env python3
"""trader-budget: size the position to the budget and the max loss per trade,
in any market, always in US dollars. Writes ONE proposed order (a ticket), places nothing.

  size.py                         # trader/plan.json + trader/config.json
  size.py --write                 # -> trader/orders.json
  size.py --limit --write         # orden límite al precio de entrada del plan
  size.py --limit 5300 --json

Limits (the smallest wins): max loss per trade, position cap, max order, cash
after the buffer, and the crypto cap. Quantities follow the market's lot
(whole shares, 100-share lots in Tokyo, 1,000-unit micro lots in forex,
fractions in crypto). Limits and prices are in USD (the data layer already
converted every series to dollars).
"""
import argparse
import datetime as dt
import hashlib
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tm_core as T  # noqa: E402


def fingerprint(o):
    keys = ("symbol", "side", "qty", "type", "limit_price", "stop", "target")
    raw = json.dumps({k: o.get(k) for k in keys}, sort_keys=True)
    return hashlib.sha1(raw.encode()).hexdigest()[:12]


def holdings_value(portfolio, symbol=None, market=None):
    tot = 0.0
    for h in (portfolio or {}).get("positions", []):
        if symbol and h.get("symbol") != symbol:
            continue
        if market and h.get("market") != market:
            continue
        tot += float(h.get("value_base") or 0)
    return tot


def main(argv=None):
    ap = argparse.ArgumentParser(description="Tamaño de posición multimercado")
    T.add_common(ap)
    ap.add_argument("--plan")
    ap.add_argument("--config")
    ap.add_argument("--limit", nargs="?", const=True, default=None)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)

    cfg = T.load_config(a.config)
    plan = T.read_json(a.plan or T.tpath("plan.json"))
    if not plan:
        T.die("No hay trader/plan.json. Corré /trader-exit primero.")
    if not cfg["_found"]:
        print("Aviso: no hay trader/config.json; uso los valores por defecto (presupuesto %s %s). "
              "Copiá config.example.json y completalo." % (T.money(cfg["budget"]), "USD"))
    markets = T.load_markets()
    k = plan.get("market") or T.market_of(plan["symbol"], None, markets)[0]
    p = markets.get(k, {})
    base = cur = "USD"
    if (plan.get("currency") or "USD").upper() not in ("USD", "USDT", "USDC"):
        T.die("El plan está en %s. Rehacelo con /trader-exit: todo el paquete trabaja en USD." % plan.get("currency"))
    sym = plan["symbol"]

    mult = T.multiplier(sym, k, cfg)
    if mult is None:
        T.die("Falta el multiplicador del contrato de %s. Cargalo en trader/config.json -> "
              "multipliers {\"%s\": N} con el dato de la bolsa. No se estima." % (sym, sym))

    entry = float(plan["entry"])
    stop, target = float(plan["stop"]), float(plan["target"])
    prices = T.read_json(T.tpath("prices.json"), {}) or {}
    fresh = (prices.get("prices") or {}).get(sym)
    note_price = ""
    if fresh and fresh > entry and a.limit is None:
        note_price = "precio fresco %s sobre la entrada del plan: se mide el riesgo desde ahí" % T.price_str(fresh)
        entry = float(fresh)
    order_type, limit_price = "market", None
    if a.limit is not None:
        order_type = "limit"
        limit_price = float(plan["entry"]) if a.limit is True else float(a.limit)
        entry = limit_price

    fx, fx_note = 1.0, ""

    fee = float(cfg.get("fees_pct") or 0) / 100.0
    risk_unit = (entry - stop) * mult
    if risk_unit <= 0:
        T.die("NO: el stop está en o sobre la entrada (%s)." % T.price_str(entry))
    loss_unit_base = (risk_unit + (entry + stop) * mult * fee) * fx
    entry_base = entry * mult * fx
    budget = float(cfg["budget"])
    port = T.read_json(T.tpath("portfolio.json"), {}) or {}
    cash = float(port.get("cash_base", budget))
    buffer_amt = budget * float(cfg["cash_buffer_pct"]) / 100.0

    limits = {
        "pérdida máxima por trade": float(cfg["max_loss_per_trade"]) / loss_unit_base,
        "tope de posición": max(0.0, budget * float(cfg["max_position_pct"]) / 100.0
                                - holdings_value(port, sym)) / entry_base,
        "orden máxima": float(cfg["max_order"]) / (entry_base * (1 + fee)),
        "efectivo después del colchón": max(0.0, cash - buffer_amt) / (entry_base * (1 + fee)),
    }
    if k == "crypto":
        limits["tope cripto"] = max(0.0, budget * float(cfg.get("max_crypto_pct", 100)) / 100.0
                                    - holdings_value(port, market="crypto")) / entry_base
    step = T.qty_step(p, cfg, k)
    binding = min(limits, key=limits.get)
    qty = T.floor_step(limits[binding], step)

    if qty <= 0:
        unit = "%s %s" % (T.money(loss_unit_base), base)
        T.die("NO: con %s el mínimo operable (%s unidad%s) ya supera tu límite. Riesgo por unidad %s. "
              "Opciones: un stop más cerca o un límite mayor; no achico la regla por vos." % (
                  binding, "%g" % step, "es" if step != 1 else "", unit))
    cost_local = qty * entry * mult
    cost_base = cost_local * fx
    fees_base = qty * entry * mult * fee * fx
    max_loss_base = qty * loss_unit_base
    if cost_base < float(cfg["min_order"]):
        T.die("NO: la orden (%s %s) queda bajo el mínimo de %s %s." % (
            T.money(cost_base), base, T.money(cfg["min_order"]), base))

    order = {"symbol": sym, "market": k, "side": "buy", "qty": qty, "type": order_type,
             "limit_price": limit_price, "time_in_force": "day" if plan.get("style") == "intraday" else "gtc",
             "entry_ref": entry, "stop": stop, "target": target, "currency": cur,
             "multiplier": mult, "cost": round(cost_local, 2), "cost_base": round(cost_base, 2),
             "fees_est_base": round(fees_base, 2), "max_loss_base": round(max_loss_base, 2),
             "fx": fx, "reward_risk": plan.get("reward_risk"),
             "style": plan.get("style"), "flat_by": plan.get("flat_by"), "binding_limit": binding,
             "plan_date": plan.get("date"),
             "why": "%s en %s: %s unidades, limita %s" % (plan.get("setup"), sym, ("%g" % qty), binding),
             "created": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    order["fingerprint"] = fingerprint(order)
    if a.write:
        T.write_json(T.tpath("orders.json"), {"orders": [order]})
    if a.json:
        print(json.dumps(order, ensure_ascii=False, indent=2))
        return 0
    print("Tamaño: %s %s %s (%s)" % ("COMPRA", "%g" % qty, sym, order_type +
                                     (" a " + T.price_str(limit_price) if limit_price else "")))
    print("  Entrada ref.  %s %s%s" % (T.price_str(entry), cur, ("  (" + note_price + ")") if note_price else ""))
    print("  Stop / obj.   %s / %s" % (T.price_str(stop), T.price_str(target)))
    print("  Costo         %s USD%s" % (T.money(cost_local), (" (multiplicador %g)" % mult) if mult != 1 else ""))
    print("  Pérdida máx.  %s %s en el stop, comisiones estimadas incluidas" % (T.money(max_loss_base), base))
    print("  Límites (unidades): " + " · ".join("%s %s" % (n, "%g" % T.floor_step(v, step)) for n, v in limits.items()))
    print("  Manda: %s" % binding)
    if a.write:
        print("-> %s  (siguiente: /trader-risk)" % T.tpath("orders.json"))
    print("Es una propuesta. No se envió nada a ningún broker.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
