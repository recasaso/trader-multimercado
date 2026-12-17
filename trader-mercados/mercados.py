#!/usr/bin/env python3
"""trader-mercados: the market layer of the pack.

  mercados.py list                         # presets (us, byma, crypto, forex, futures, b3...)
  mercados.py info GGAL.BA                 # market, currency, session, open/closed, last price
  mercados.py info BTC --market crypto

Every price is shown in US dollars: on BYMA the dollar species (GGALD.BA),
anywhere else a date-by-date conversion.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tm_core as T  # noqa: E402


def cmd_list(a):
    ms = T.load_markets()
    rows = []
    for k in sorted(ms):
        m = ms[k]
        rows.append({"mercado": k, "nombre": m.get("name"), "sufijo": m.get("suffix"),
                     "sesion": m.get("session"),
                     "tipo": m.get("kind"), "lote": m.get("lot"), "tick": m.get("tick")})
    if a.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return 0
    print("%-9s %-38s %-6s %-12s %-6s %s" % ("mercado", "nombre", "sufijo", "sesión local", "tipo", "lote"))
    for r in rows:
        print("%-9s %-38s %-6s %-12s %-6s %s" % (r["mercado"], r["nombre"][:38], r["sufijo"] or "-",
                                              r["sesion"], r["tipo"], r["lote"] or "fracc."))
    print("\nTodos los precios se muestran en USD. Agregá o corregí mercados en trader/mercados.json (mismo formato). "
          "Las horas reales de cada día las informa la fuente de datos.")
    return 0


def cmd_info(a):
    cfg = T.load_config()
    s, k, p = T.load_symbol(a.symbol, a, "5m", "5d", cfg)
    now = int(T.now_utc(a.now).timestamp())
    clk = T.market_clock(s, p, now)
    m = s.meta
    out = {"symbol": s.symbol, "market": k, "market_name": p.get("name"),
           "exchange": m.get("fullExchangeName") or m.get("exchangeName"),
           "instrument": m.get("instrumentType"), "currency": "USD",
           "price": s.last_price(), "previous_close": m.get("chartPreviousClose"),
           "kind": p.get("kind"), "lot": p.get("lot"), "tick": p.get("tick"),
           "clock": clk.get("text"), "status": clk.get("status"), "source": s.source}
    out["usd_note"] = s.meta.get("usd_note")
    if a.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0
    print("%s  ·  %s (%s)  ·  %s" % (out["symbol"], out["market_name"], k, out["exchange"] or "-"))
    print("  Tipo        %s" % (out["instrument"] or "-"))
    print("  Último      %s %s (fuente %s, gratis y con demora)" % (T.price_str(out["price"]), out["currency"], s.source))
    print("  Reloj       %s" % out["clock"])
    print("  Lote        %s   Tick %s" % (out["lot"] or "fraccionable", out["tick"] or "libre"))
    if out.get("usd_note"):
        print("  En dólares  %s" % out["usd_note"])
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Mercados y relojes (todo en USD)")
    sp = ap.add_subparsers(dest="cmd", required=True)
    T.add_common(sp.add_parser("list"))
    p = T.add_common(sp.add_parser("info"))
    p.add_argument("symbol")
    a = ap.parse_args(argv)
    try:
        return {"list": cmd_list, "info": cmd_info}[a.cmd](a)
    except LookupError as e:
        print(str(e))
        return 1


if __name__ == "__main__":
    sys.exit(main())
