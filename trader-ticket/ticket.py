#!/usr/bin/env python3
"""trader-ticket: the order ticket you load YOURSELF at your broker or
exchange. Replaces the original's broker skill: this pack never connects to a
broker, never asks for keys and never sends an order.

  ticket.py show                                   # tickets READY (risk PASS today) or not
  ticket.py log --index 1 --status cargada --reply "la cargué en mi broker"
  ticket.py log --index 1 --status descartada
  ticket.py fill --symbol GGAL.BA --side buy --qty 279 --price 5330
  ticket.py close --symbol GGAL.BA                 # ticket de venta por lo que tenés
  ticket.py journal                                # el diario de hoy
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tm_core as T  # noqa: E402


def today(cfg):
    off = cfg.get("day_offset_hours")
    off = int(off * 3600) if off is not None else time.localtime().tm_gmtoff
    return T.ts_local(int(time.time()), off).strftime("%Y-%m-%d")


def risk_state():
    return T.read_json(T.tpath("state", "risk.json"), {}) or {}


def verdict_for(o, idx, day):
    st = risk_state()
    if st.get("day") != day:
        return None
    vs = [v for v in st.get("verdicts", []) if v.get("fingerprint") == o.get("fingerprint")]
    return vs[-1] if vs else None


def render(o, i, n, v, cfg):
    side = "COMPRA" if o["side"] == "buy" else "VENTA"
    cur = o.get("currency") or ""
    lines = ["TICKET %d de %d  ·  para cargar a mano en tu broker o exchange" % (i, n),
             "  %s %g %s, %s%s, validez %s" % (side, float(o["qty"]), o["symbol"],
                                                "a mercado" if o.get("type") == "market" else "límite",
                                                (" " + T.price_str(o["limit_price"]) + " " + cur) if o.get("limit_price") else "",
                                                "el día" if o.get("time_in_force") == "day" else "hasta cancelar")]
    if o.get("stop"):
        lines.append("  stop-loss    %s %s  (orden stop de venta por %g)" % (T.price_str(o["stop"]), cur, float(o["qty"])))
    if o.get("target"):
        lines.append("  take-profit  %s %s  (orden límite de venta por %g)" % (T.price_str(o["target"]), cur, float(o["qty"])))
    if o.get("stop") and o.get("target"):
        lines.append("  Si tu plataforma tiene OCO o bracket, cargá stop y objetivo juntos; si no, usá /trader-alerts.")
    if o.get("max_loss_base") is not None:
        lines.append("  pérdida máx. ~%s %s si el stop se ejecuta en el stop (puede ser peor en un gap)" % (
            T.money(o["max_loss_base"]), "USD"))
    if o.get("cost") is not None:
        lines.append("  costo ~%s USD" % T.money(o["cost"]))
    if o.get("flat_by"):
        lines.append("  cerrar antes de las %s hora local" % o["flat_by"])
    if o.get("why"):
        lines.append("  por qué: %s" % o["why"])
    if v is None:
        lines.append("  NO LISTO: trader-risk no lo controló hoy. Corré /trader-risk.")
    elif v["verdict"] != "PASS":
        lines.append("  BLOQUEADO: " + "; ".join(v["reasons"]))
    else:
        lines.append("  LISTO: trader-risk PASS. Nada se envía desde acá: la decisión y la carga son tuyas.")
    return "\n".join(lines)


def cmd_show(a):
    cfg = T.load_config()
    doc = T.read_json(T.tpath("orders.json"), {}) or {}
    orders = doc.get("orders") or []
    if not orders:
        T.die("No hay órdenes. Corré /trader-budget.")
    day = today(cfg)
    for i, o in enumerate(orders, 1):
        print(render(o, i, len(orders), verdict_for(o, i, day), cfg))
        print()
    print(T.DISCLAIMER)
    return 0


def journal():
    return T.read_json(T.tpath("state", "journal.json"), {"entries": []}) or {"entries": []}


def cmd_log(a):
    cfg = T.load_config()
    doc = T.read_json(T.tpath("orders.json"), {}) or {}
    orders = doc.get("orders") or []
    if not 1 <= a.index <= len(orders):
        T.die("No existe el ticket %d." % a.index)
    o = orders[a.index - 1]
    v = verdict_for(o, a.index, today(cfg))
    if a.status == "cargada" and (not v or v["verdict"] != "PASS"):
        print("Aviso: este ticket no tiene un PASS de trader-risk hoy. Se registra igual, porque la carga ya es tuya.")
    j = journal()
    j["entries"].append({"day": today(cfg), "at": T.now_utc().strftime("%Y-%m-%dT%H:%M:%SZ"),
                         "symbol": o["symbol"], "side": o["side"], "qty": o["qty"], "status": a.status,
                         "max_loss_base": o.get("max_loss_base"), "fingerprint": o.get("fingerprint"),
                         "reply": a.reply, "price": a.price})
    T.write_json(T.tpath("state", "journal.json"), j)
    print("Registrado: ticket %d %s (%s %g %s)." % (a.index, a.status, o["side"], float(o["qty"]), o["symbol"]))
    return 0


def cmd_fill(a):
    cfg = T.load_config()
    port = T.read_json(T.tpath("portfolio.json"), None) or {"cash_base": float(cfg["budget"]), "positions": []}
    k = T.market_of(a.symbol)[0]
    cur = "USD"
    mult = T.multiplier(a.symbol, k, cfg) or 1.0
    fxv = 1.0
    val = a.qty * a.price * mult * fxv
    fee = val * float(cfg.get("fees_pct") or 0) / 100.0
    pos = next((p for p in port["positions"] if p["symbol"] == a.symbol), None)
    if a.side == "buy":
        if not pos:
            pos = {"symbol": a.symbol, "market": k, "qty": 0.0, "avg": 0.0, "currency": cur}
            port["positions"].append(pos)
        pos["avg"] = (pos["avg"] * pos["qty"] + a.price * a.qty) / (pos["qty"] + a.qty)
        pos["qty"] += a.qty
        port["cash_base"] = port.get("cash_base", float(cfg["budget"])) - val - fee
    else:
        if not pos or pos["qty"] + 1e-12 < a.qty:
            T.die("No tenés %g de %s registradas." % (a.qty, a.symbol))
        pos["qty"] -= a.qty
        port["cash_base"] = port.get("cash_base", float(cfg["budget"])) + val - fee
        if pos["qty"] <= 1e-12:
            port["positions"].remove(pos)
            pos = None
    if pos:
        pos["value_base"] = round(pos["qty"] * a.price * mult * fxv, 2)
    port["as_of"] = T.now_utc().strftime("%Y-%m-%dT%H:%M:%SZ")
    T.write_json(T.tpath("portfolio.json"), port)
    j = journal()
    j["entries"].append({"day": today(cfg), "at": port["as_of"], "symbol": a.symbol, "side": a.side,
                         "qty": a.qty, "price": a.price, "status": "ejecutada", "kind": "fill"})
    T.write_json(T.tpath("state", "journal.json"), j)
    print("Ejecución registrada: %s %g %s a %s. Efectivo %s %s." % (
        a.side, a.qty, a.symbol, T.price_str(a.price), T.money(port["cash_base"]), "USD"))
    return 0


def cmd_close(a):
    port = T.read_json(T.tpath("portfolio.json"), {}) or {}
    pos = next((p for p in port.get("positions", []) if p["symbol"] == a.symbol), None)
    qty = a.qty or (pos or {}).get("qty")
    if not qty:
        T.die("No hay posición registrada en %s; pasá --qty." % a.symbol)
    o = {"symbol": a.symbol, "market": T.market_of(a.symbol)[0], "side": "sell", "qty": qty,
         "type": "market", "time_in_force": "day", "why": "cerrar la posición"}
    import hashlib
    o["fingerprint"] = hashlib.sha1(json.dumps(o, sort_keys=True).encode()).hexdigest()[:12]
    T.write_json(T.tpath("orders.json"), {"orders": [o]})
    print("Ticket de venta de %g %s en trader/orders.json. Siguiente: /trader-risk y después cargalo vos." % (qty, a.symbol))
    print("Si tenías stop y objetivo cargados, cancelalos antes en tu plataforma.")
    return 0


def cmd_journal(a):
    cfg = T.load_config()
    d = a.day or today(cfg)
    rows = [e for e in journal()["entries"] if e.get("day") == d]
    if not rows:
        print("Sin registros el %s." % d)
        return 0
    risk = sum(float(e.get("max_loss_base") or 0) for e in rows if e.get("status") == "cargada")
    for e in rows:
        print("%s  %-10s %-4s %-10g %s%s" % (e["at"][11:16], e["status"], e["side"], float(e["qty"]), e["symbol"],
                                           (" a " + T.price_str(e["price"])) if e.get("price") else ""))
    print("Riesgo cargado hoy: %s %s (límite %s)." % (T.money(risk), "USD", T.money(cfg["max_daily_loss"])))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Tickets para cargar a mano (sin broker)")
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("show")
    p = sp.add_parser("log")
    p.add_argument("--index", type=int, required=True)
    p.add_argument("--status", choices=["cargada", "descartada"], required=True)
    p.add_argument("--reply", default="")
    p.add_argument("--price", type=float)
    p = sp.add_parser("fill")
    p.add_argument("--symbol", required=True)
    p.add_argument("--side", choices=["buy", "sell"], required=True)
    p.add_argument("--qty", type=float, required=True)
    p.add_argument("--price", type=float, required=True, help="precio de ejecución en USD")
    p = sp.add_parser("close")
    p.add_argument("--symbol", required=True)
    p.add_argument("--qty", type=float)
    p = sp.add_parser("journal")
    p.add_argument("--day")
    a = ap.parse_args(argv)
    return {"show": cmd_show, "log": cmd_log, "fill": cmd_fill, "close": cmd_close, "journal": cmd_journal}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
