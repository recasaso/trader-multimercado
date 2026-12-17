#!/usr/bin/env python3
"""trader-exit: stop and target BEFORE the entry, on any market.

  exit.py plan                                   # trader/entry.json, stop or-mid, objetivo 2R
  exit.py plan --stop atr:1.5 --target 2R --write
  exit.py plan --stop swing:10 --target 3R       # mínimo de las últimas 10 velas
  exit.py plan --symbol BTC-USD --entry 45000 --stop pct:3 --target 2R --style swing
  exit.py show

Stops: or-mid | or-low | price:X | pct:X | atr:K | swing:N
Targets: 1R | 1.5R | 2R | 3R ... | price:X
Long only (as the original). Writes trader/plan.json.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tm_core as T  # noqa: E402


def compute(entry, a, preset, bars, or_high=None, or_low=None):
    tick = preset.get("tick") or 0
    rule = a.stop
    if rule == "or-mid":
        if or_high is None:
            raise ValueError("No hay rango de apertura: elegí --stop pct:X, atr:K, swing:N o price:X.")
        raw = (or_high + or_low) / 2.0
        why = "punto medio del rango de apertura (%s + %s) / 2" % (T.price_str(or_high), T.price_str(or_low))
    elif rule == "or-low":
        if or_low is None:
            raise ValueError("No hay rango de apertura.")
        raw, why = or_low, "mínimo del rango de apertura"
    elif rule.startswith("price:"):
        raw, why = float(rule[6:]), "precio elegido"
    elif rule.startswith("pct:"):
        pct = float(rule[4:])
        raw, why = entry * (1 - pct / 100.0), "%s%% bajo la entrada" % rule[4:]
    elif rule.startswith("atr:"):
        k = float(rule[4:])
        if not bars or len(bars) < 2:
            raise ValueError("El stop ATR necesita velas (sin datos).")
        a14 = T.atr(bars, 14)
        raw = entry - k * a14
        why = "%s x ATR14 (%s) bajo la entrada%s" % (rule[4:], T.price_str(a14),
                                                     "" if len(bars) > 14 else ", con menos de 14 velas")
    elif rule.startswith("swing:"):
        n = int(rule[6:])
        if not bars or len(bars) < n:
            raise ValueError("Pocas velas para swing:%d." % n)
        raw = min(b["l"] for b in bars[-n:])
        if tick:
            raw -= tick
        why = "mínimo de las últimas %d velas, un tick abajo" % n
    else:
        raise ValueError("Stop desconocido: %s" % rule)
    stop = T.round_to_tick(raw, tick, "down")
    if stop >= entry:
        raise ValueError("El stop (%s) quedó en o sobre la entrada (%s). Para un largo tiene que ir abajo." % (
            T.price_str(stop), T.price_str(entry)))
    risk = entry - stop
    if risk / entry < 0.0005:
        raise ValueError("Riesgo de %.3f%%: demasiado ajustado para sobrevivir al spread." % (risk / entry * 100))
    t = a.target
    if t.startswith("price:"):
        target = T.round_to_tick(float(t[6:]), tick, "nearest")
        r_mult = (target - entry) / risk
        twhy = "precio elegido"
    else:
        r_mult = float(t.rstrip("Rr"))
        target = T.round_to_tick(entry + r_mult * risk, tick, "nearest")
        twhy = "%sR (%s veces el riesgo)" % (t.rstrip("Rr"), t.rstrip("Rr"))
    if target <= entry:
        raise ValueError("El objetivo quedó en o bajo la entrada.")
    return {"stop": stop, "stop_rule": rule, "stop_why": why, "target": target, "target_r": round(r_mult, 2),
            "target_why": twhy, "risk_per_unit": round(risk, 10), "risk_pct": risk / entry * 100,
            "reward_risk": round((target - entry) / risk, 2)}


def cmd_plan(a):
    cfg = T.load_config()
    ent = {} if a.symbol else (T.read_json(T.tpath("entry.json"), {}) or {})
    sym = a.symbol or ent.get("symbol")
    if not sym:
        T.die("No hay trader/entry.json. Corré /trader-entry o pasá --symbol y --entry.")
    if ent and ent.get("status") != "triggered" and a.entry is None:
        T.die("La entrada de %s no disparó todavía (%s). Usá --entry PRECIO para planear por adelantado." % (
            sym, ent.get("status")))
    entry = a.entry if a.entry is not None else ent.get("price")
    if entry is None:
        T.die("Falta el precio de entrada (--entry).")
    interval = a.interval or ent.get("interval") or ("1d" if a.style == "swing" else "5m")
    bars, s = [], None
    needs_bars = a.stop.startswith(("atr:", "swing:"))
    try:
        s, k, p = T.load_symbol(sym, a, interval, "1y" if interval == "1d" else "5d", cfg)
        cut = ent.get("bar_time")
        bars = [b for b in s.bars if cut is None or b["t"] <= cut]
        sym = s.symbol
    except LookupError as e:
        if needs_bars:
            T.die(str(e))
        k, p = T.market_of(sym, None, None, a.market)
    style = a.style or ("swing" if interval in ("1d", "1wk") else "intraday")
    try:
        r = compute(float(entry), a, p, bars, a.or_high or ent.get("or_high"), a.or_low or ent.get("or_low"))
    except ValueError as e:
        T.die("NO: %s (precios en USD%s)" % (e, (", " + s.meta["usd_note"]) if s and s.meta.get("usd_note") else ""))
    flat_by = None
    if style == "intraday" and not T.is_24h(p):
        flat_by = a.flat_by or cfg.get("flat_by") or p.get("flat_by")
    plan = {"symbol": sym, "market": k, "currency": "USD",
            "side": "long", "style": style, "interval": interval, "setup": a.setup or ent.get("setup") or "manual",
            "date": ent.get("date") or T.now_utc(a.now).strftime("%Y-%m-%d"),
            "entry": float(entry), "entry_time": ent.get("time"), "entry_bar_time": ent.get("bar_time"),
            "or_high": ent.get("or_high") or a.or_high, "or_low": ent.get("or_low") or a.or_low,
            "flat_by": flat_by, "time_stop_bars": a.time_stop, "tick": p.get("tick"), "lot": p.get("lot"),
            "offset": ent.get("offset") or (s.offset if s else 0)}
    plan.update(r)
    if a.write:
        T.write_json(T.tpath("plan.json"), plan)
    if a.json:
        print(json.dumps(plan, ensure_ascii=False, indent=2))
        return 0
    render(plan)
    mrr = cfg.get("min_reward_risk")
    if mrr and plan["reward_risk"] < mrr:
        print("  Nota: reward:risk %.2f está bajo tu mínimo %.2f; trader-risk lo va a bloquear." % (plan["reward_risk"], mrr))
    if a.write:
        print("-> %s" % T.tpath("plan.json"))
    print("Un stop es un plan, no una garantía: un gap o un mercado rápido puede ejecutarlo peor.")
    return 0


def render(plan):
    cur = plan.get("currency") or ""
    print("Plan de salida: %s largo (%s, %s, %s)" % (plan["symbol"], plan["market"], plan["style"], plan["interval"]))
    print("  Entrada       %s %s%s" % (T.price_str(plan["entry"]), cur,
                                       (" a las " + plan["entry_time"]) if plan.get("entry_time") else ""))
    print("  Stop          %s  %s" % (T.price_str(plan["stop"]), plan["stop_why"]))
    print("  Objetivo      %s  %s" % (T.price_str(plan["target"]), plan["target_why"]))
    print("  Riesgo/unidad %s (%.2f%% de la entrada)" % (T.price_str(plan["risk_per_unit"]), plan["risk_pct"]))
    print("  Reward:risk   %.2f" % plan["reward_risk"])
    if plan.get("flat_by"):
        print("  Cerrar antes  %s hora local, gane o pierda: sin pase a la noche" % plan["flat_by"])
    elif plan.get("time_stop_bars"):
        print("  Stop temporal %d velas" % plan["time_stop_bars"])


def cmd_show(a):
    plan = T.read_json(T.tpath("plan.json"))
    if not plan:
        T.die("No hay trader/plan.json.")
    if a.json:
        print(json.dumps(plan, ensure_ascii=False, indent=2))
    else:
        render(plan)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Plan de salida multimercado")
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = T.add_common(sp.add_parser("plan"))
    p.add_argument("--symbol")
    p.add_argument("--entry", type=float)
    p.add_argument("--stop", default="or-mid")
    p.add_argument("--target", default="2R")
    p.add_argument("--or-high", type=float)
    p.add_argument("--or-low", type=float)
    p.add_argument("--style", choices=["intraday", "swing"])
    p.add_argument("--interval")
    p.add_argument("--setup")
    p.add_argument("--flat-by")
    p.add_argument("--time-stop", type=int, help="velas máximas en el trade (swing)")
    p.add_argument("--write", action="store_true")
    T.add_common(sp.add_parser("show"))
    a = ap.parse_args(argv)
    return {"plan": cmd_plan, "show": cmd_show}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
