#!/usr/bin/env python3
"""trader-timemachine: 10,000 replays of the plan from the asset's own bars,
plus every past time the same rule fired. Any market, crypto included.

  timemachine.py run                         # trader/plan.json, 10.000 réplicas, semilla 19
  timemachine.py run --write                 # -> trader/timemachine.json
  timemachine.py run --horizon 20            # swing: 20 velas hacia adelante
  timemachine.py run --symbol BTC-USD --entry 45000 --stop 43650 --target 47700 --interval 1d

Intraday on a session market: each replay walks the rest of the session, each
bar drawn from past bars at the same time of day (+-2 bars). 24h markets:
same, by UTC time of day. Swing (daily or weekly bars): blocks of 5 past bars
drawn at random, for --horizon bars. It is a simulation built from the
asset's own recent bars, not a prediction.
"""
import argparse
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tm_core as T  # noqa: E402

RANGE = {"1m": "7d", "2m": "60d", "5m": "60d", "15m": "60d", "30m": "60d", "60m": "730d",
         "1h": "730d", "1d": "5y", "1wk": "10y"}


def ratios(prev_c, b):
    return (b["o"] / prev_c, b["h"] / prev_c, b["l"] / prev_c, b["c"] / prev_c)


def walk(price, draws, stop, target):
    """Walk bars from price; stop checked first. Returns (outcome, last_price, path)."""
    path = []
    for (ro, rh, rl, rc) in draws:
        o, h, l, c = price * ro, price * rh, price * rl, price * rc
        if o <= stop or l <= stop:
            return "stop", min(o, stop), path
        if o >= target or h >= target:
            return "target", max(o, target) if o >= target else target, path
        price = c
        path.append(c)
    return "neither", price, path


def r_of(outcome, last, entry, risk, target_r):
    if outcome == "stop":
        return -1.0
    if outcome == "target":
        return target_r
    return (last - entry) / risk


def full_sessions(s):
    out = []
    for sess, bars in s.by_session():
        if bars and len(bars) == s.expected_bars(sess):
            out.append((sess, bars))
    return out


def intraday_pool(sessions):
    """pool[i] = list of ratio tuples for bar index i (vs previous close)."""
    pool = {}
    for sess, bars in sessions:
        for i in range(1, len(bars)):
            pool.setdefault(i, []).append(ratios(bars[i - 1]["c"], bars[i]))
    return pool


def verdict(tp, sp, ne, target_r, avg_r):
    hit = tp + sp
    if hit == 0:
        return "Ninguna réplica tocó stop ni objetivo: el horizonte es corto para este plan."
    need = 1.0 / (1.0 + target_r) * 100
    got = tp / hit * 100
    d = got - need
    if abs(d) < 5:
        v = "Cerca de una moneda al aire" if abs(target_r - 1) < 0.01 else "Cerca del punto de equilibrio"
    elif abs(d) < 15:
        v = "Se inclina hacia el objetivo" if d > 0 else "Se inclina hacia el stop"
    else:
        v = "Fuertemente hacia el objetivo" if d > 0 else "Fuertemente hacia el stop"
    txt = "%s: de las réplicas que tocaron un lado, %.1f%% fue objetivo; con %sR el equilibrio es %.1f%%." % (
        v, got, ("%g" % round(target_r, 2)), need)
    if ne > 40:
        txt += " Más del 40% no tocó ninguno: decide el precio al final del horizonte."
    if (avg_r > 0) != (d > 0) and abs(d) >= 5:
        txt += " El R promedio (%+.2f) apunta al otro lado." % avg_r
    return txt


def history_intraday(sessions, plan, s, end_index_fn):
    """Re-run an opening-range plan on past full sessions."""
    if plan.get("setup") != "orb" or plan.get("or_high") is None:
        return None
    n_or = None
    or_span = None
    res = {"fired": 0, "target": 0, "stop": 0, "neither": 0, "r": []}
    # opening-range length in bars from the plan's range: count bars of the plan day is unknown
    # offline, so use the market preset's minutes
    n_or = max(1, int(plan.get("or_minutes", 15) * 60 // s.step))
    rule = plan.get("stop_rule", "")
    for sess, bars in sessions:
        rng = bars[:n_or]
        hi, lo = max(b["h"] for b in rng), min(b["l"] for b in rng)
        end_i = end_index_fn(sess, bars)
        for i in range(n_or, end_i):
            if bars[i]["c"] > hi:
                entry = bars[i]["c"]
                if rule == "or-low":
                    stop = lo
                elif rule.startswith("pct:"):
                    stop = entry * (1 - float(rule[4:]) / 100)
                elif rule == "or-mid":
                    stop = (hi + lo) / 2
                else:
                    stop = entry * (1 - plan["risk_pct"] / 100)
                if stop >= entry:
                    break
                risk = entry - stop
                target = entry + plan["target_r"] * risk
                draws = [ratios(bars[j - 1]["c"], bars[j]) for j in range(i + 1, end_i)]
                oc, last, _ = walk(entry, draws, stop, target)
                res["fired"] += 1
                res[oc] += 1
                res["r"].append(r_of(oc, last, entry, risk, plan["target_r"]))
                break
    return res


def history_daily(bars, plan, horizon):
    setup = plan.get("setup") or ""
    if not setup.startswith("breakout") and setup not in ("bull_flag", "reclaim_ma20"):
        return None
    n = int(plan.get("lookback") or 20)
    res = {"fired": 0, "target": 0, "stop": 0, "neither": 0, "r": []}
    rule = plan.get("stop_rule", "")
    i = n + 1
    while i < len(bars) - 1:
        hi = max(b["h"] for b in bars[i - n:i])
        if bars[i]["c"] > hi and bars[i - 1]["c"] <= max(b["h"] for b in bars[i - n - 1:i - 1]):
            entry = bars[i]["c"]
            if rule.startswith("atr:"):
                stop = entry - float(rule[4:]) * T.atr(bars[max(0, i - 60):i + 1], 14)
            elif rule.startswith("swing:"):
                stop = min(b["l"] for b in bars[i - int(rule[6:]) + 1:i + 1])
            elif rule.startswith("pct:"):
                stop = entry * (1 - float(rule[4:]) / 100)
            else:
                stop = entry * (1 - plan["risk_pct"] / 100)
            if stop < entry:
                risk = entry - stop
                target = entry + plan["target_r"] * risk
                fut = bars[i + 1:i + 1 + horizon]
                draws = [ratios(fut[j - 1]["c"] if j else entry, fut[j]) for j in range(len(fut))]
                oc, last, _ = walk(entry, draws, stop, target)
                res["fired"] += 1
                res[oc] += 1
                res["r"].append(r_of(oc, last, entry, risk, plan["target_r"]))
                i += max(1, len(fut))
                continue
        i += 1
    return res


def pct(xs, q):
    if not xs:
        return None
    xs = sorted(xs)
    k = (len(xs) - 1) * q / 100.0
    f = int(k)
    c = min(f + 1, len(xs) - 1)
    return xs[f] + (xs[c] - xs[f]) * (k - f)


def cmd_run(a):
    cfg = T.load_config()
    plan = {} if a.symbol else (T.read_json(a.plan or T.tpath("plan.json"), {}) or {})
    if a.symbol:
        plan = {"symbol": a.symbol, "entry": a.entry, "stop": a.stop, "target": a.target,
                "interval": a.interval or "1d", "setup": a.setup or "manual"}
        if None in (a.entry, a.stop, a.target):
            T.die("Con --symbol hacen falta --entry, --stop y --target.")
        risk = a.entry - a.stop
        plan.update(risk_per_unit=risk, risk_pct=risk / a.entry * 100,
                    target_r=(a.target - a.entry) / risk, stop_rule="price:%s" % a.stop)
    if not plan:
        T.die("No hay trader/plan.json. Corré /trader-exit primero o pasá el plan con --symbol.")
    entry, stop, target = float(plan["entry"]), float(plan["stop"]), float(plan["target"])
    if not stop < entry < target:
        T.die("El plan no cierra: para un largo, stop < entrada < objetivo.")
    risk = entry - stop
    target_r = (target - entry) / risk
    interval = a.interval or plan.get("interval") or "5m"
    s, k, p = T.load_symbol(plan["symbol"], a, interval, RANGE.get(interval, "60d"), cfg)
    plan.setdefault("or_minutes", p.get("or_minutes", 15))
    rnd = random.Random(a.seed)
    intraday = s.step < 86400
    end_note = ""
    if intraday:
        sessions = full_sessions(s)
        cut = plan.get("entry_bar_time")
        if cut:
            sessions = [x for x in sessions if x[0]["end"] <= cut]
        if len(sessions) < 20:
            T.die("Hay %d sesiones completas antes del plan; hacen falta 20 para una muestra justa." % len(sessions))
        pool = intraday_pool(sessions)
        n_bars = len(sessions[-1][1])
        # entry index: position of the entry bar inside its session
        if cut:
            e_sess = next((x for x in s.by_session() if x[0]["start"] <= cut < x[0]["end"]), None)
            if not e_sess:
                T.die("La vela de entrada no está en los datos.")
            e_idx = int((cut - e_sess[0]["start"]) // s.step)
        else:
            e_idx = 0
        end_idx = n_bars
        flat = plan.get("flat_by")
        off = sessions[-1][0]["gmtoffset"]

        def end_index_fn(sess, bars):
            if flat and not T.is_24h(p):
                loc = T.ts_local(sess["start"], sess["gmtoffset"])
                m0 = loc.hour * 60 + loc.minute
                return min(len(bars), max(1, int((T.hm_to_min(flat) - m0) * 60 // s.step)))
            return len(bars)

        end_idx = end_index_fn(sessions[-1][0], sessions[-1][1])
        if a.horizon:
            end_idx = min(n_bars, e_idx + 1 + a.horizon)
        end_note = "hasta %s" % (("las " + flat + " (cerrar antes)") if flat and not T.is_24h(p) else
                                 ("%d velas" % (end_idx - e_idx - 1)) if a.horizon else "el fin de la sesión")
        steps = list(range(e_idx + 1, end_idx))
        if not steps:
            T.die("No quedan velas después de la entrada en el horizonte elegido.")

        def draw_path():
            out = []
            for i in steps:
                lo_i, hi_i = max(1, i - a.window), min(n_bars - 1, i + a.window)
                j = rnd.randint(lo_i, hi_i)
                out.append(rnd.choice(pool[j]))
            return out
        hist = history_intraday(sessions, plan, s, end_index_fn)
        sample_desc = "%d sesiones completas, velas de %s" % (len(sessions), interval)
    else:
        bars = s.bars
        cut = plan.get("entry_bar_time")
        if cut:
            bars = [b for b in bars if b["t"] <= cut]
        rets = [ratios(bars[i - 1]["c"], bars[i]) for i in range(1, len(bars))]
        if len(rets) < 120:
            T.die("Hay %d velas; hacen falta 120 para una muestra justa." % len(rets))
        horizon = a.horizon or plan.get("time_stop_bars") or 20
        block = 5

        def draw_path():
            out = []
            while len(out) < horizon:
                st = rnd.randint(0, len(rets) - block)
                out.extend(rets[st:st + block])
            return out[:horizon]
        hist = history_daily(bars, plan, horizon)
        end_note = "%d velas de %s" % (horizon, interval)
        sample_desc = "%d velas de %s (bloques de %d)" % (len(rets), interval, block)

    counts = {"target": 0, "stop": 0, "neither": 0}
    green = 0
    rs, finals = [], []
    for _ in range(a.replays):
        oc, last, _ = walk(entry, draw_path(), stop, target)
        counts[oc] += 1
        r = r_of(oc, last, entry, risk, target_r)
        rs.append(r)
        finals.append(last)
        if oc == "target" or (oc == "neither" and last > entry):
            green += 1
    n = float(a.replays)
    tp, sp_, ne = counts["target"] / n * 100, counts["stop"] / n * 100, counts["neither"] / n * 100
    avg_r = sum(rs) / n
    v = verdict(tp, sp_, ne, target_r, avg_r)
    out = {"plan": {k2: plan.get(k2) for k2 in ("symbol", "entry", "stop", "target", "interval", "setup", "stop_rule")},
           "market": k, "seed": a.seed, "replays": a.replays, "sample": sample_desc, "horizon": end_note,
           "mc": {"target_first": tp, "stop_first": sp_, "neither": ne, "green": green / n * 100,
                  "avg_r": avg_r, "final_p5": pct(finals, 5), "final_p25": pct(finals, 25),
                  "final_p50": pct(finals, 50), "final_p75": pct(finals, 75), "final_p95": pct(finals, 95)},
           "history": None, "verdict": v}
    if hist and hist["fired"]:
        out["history"] = {k2: hist[k2] for k2 in ("fired", "target", "stop", "neither")}
        out["history"]["avg_r"] = sum(hist["r"]) / len(hist["r"])
    if a.write:
        T.write_json(T.tpath("timemachine.json"), out)
    if a.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0
    print("Máquina del tiempo: %s (%s), entrada %s, stop %s, objetivo %s (%sR)" % (
        plan["symbol"], k, T.price_str(entry), T.price_str(stop), T.price_str(target), "%g" % round(target_r, 2)))
    print("  Muestra: %s. Horizonte: %s. %d réplicas, semilla %d." % (sample_desc, end_note, a.replays, a.seed))
    print("  Objetivo primero %.1f%%  ·  Stop primero %.1f%%  ·  Ninguno %.1f%%  ·  En verde %.1f%%" % (
        tp, sp_, ne, green / n * 100))
    print("  R promedio %+.2f  ·  Precio final p5 %s / p50 %s / p95 %s" % (
        avg_r, T.price_str(out["mc"]["final_p5"]), T.price_str(out["mc"]["final_p50"]), T.price_str(out["mc"]["final_p95"])))
    h = out["history"]
    if h:
        print("  Historial real de la misma regla: disparó %d veces: %d objetivo, %d stop, %d ninguno (R prom. %+.2f)." % (
            h["fired"], h["target"], h["stop"], h["neither"], h["avg_r"]))
    elif hist is None:
        print("  Historial: este setup no se puede repetir mecánicamente en el pasado (solo orb y rupturas).")
    else:
        print("  Historial: la regla no disparó en la muestra.")
    print("  Veredicto: %s" % v)
    print("Es una simulación con las velas del propio activo, no una predicción.")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Máquina del tiempo multimercado")
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = T.add_common(sp.add_parser("run"))
    p.add_argument("--plan")
    p.add_argument("--symbol")
    p.add_argument("--entry", type=float)
    p.add_argument("--stop", type=float)
    p.add_argument("--target", type=float)
    p.add_argument("--setup")
    p.add_argument("--interval")
    p.add_argument("--horizon", type=int)
    p.add_argument("--replays", type=int, default=10000)
    p.add_argument("--seed", type=int, default=19)
    p.add_argument("--window", type=int, default=2)
    p.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)
    try:
        return cmd_run(a)
    except LookupError as e:
        print(str(e))
        return 1


if __name__ == "__main__":
    sys.exit(main())
