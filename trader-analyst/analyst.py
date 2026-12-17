#!/usr/bin/env python3
"""trader-analyst: what the numbers say, on any market.

  analyst.py AAPL                  # perfil de precio + balances de la SEC (facts.py)
  analyst.py AAPL.BA --underlying AAPL   # CEDEAR (especie D, USD MEP) + balances del subyacente
  analyst.py GGAL.BA               # BYMA en USD; balances -> CNV
  analyst.py BTC-USD --coingecko   # cripto: perfil + capitalización y oferta (CoinGecko)
  analyst.py PETR4.SA              # otros mercados: perfil + dónde leer los balances

The price profile is computed from free daily bars: returns, annualized
volatility, max drawdown, 52-week range, distance to the 200-day average.
Everything is in US dollars: BYMA uses the dollar species (D), any other
currency is converted date by date.
"""
import argparse
import json
import math
import os
import subprocess
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tm_core as T  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))

FILINGS = {
    "byma": "CNV (cnv.gov.ar > Empresas > Información financiera) y el sitio de BYMA",
    "b3": "CVM (cvm.gov.br, formulários ITR/DFP) y RI de la empresa",
    "bmv": "BMV (bmv.com.mx > Emisoras > Información financiera)",
    "bme": "CNMV (cnmv.es > Información financiera)",
    "lse": "Companies House y el RNS de la LSE",
    "xetra": "Unternehmensregister y la sección de inversores",
    "euronext": "AMF (amf-france.org) y la sección de inversores",
    "tse": "EDINET (disclosure2.edinet-fsa.go.jp) y TDnet",
    "hkex": "HKEXnews (hkexnews.hk)",
    "tsx": "SEDAR+ (sedarplus.ca)",
    "asx": "ASX announcements (asx.com.au)",
}


def profile(bars, step_days=1):
    closes = [b["c"] for b in bars]
    if len(closes) < 30:
        return {}
    last = closes[-1]

    def ret(n):
        return (last / closes[-1 - n] - 1) * 100 if len(closes) > n else None
    rets = [math.log(closes[i] / closes[i - 1]) for i in range(max(1, len(closes) - 60), len(closes))]
    mu = sum(rets) / len(rets)
    vol = math.sqrt(sum((r - mu) ** 2 for r in rets) / max(1, len(rets) - 1))
    yr = closes[-252:] if len(closes) >= 252 else closes
    peak, mdd = yr[0], 0.0
    for c in yr:
        peak = max(peak, c)
        mdd = min(mdd, c / peak - 1)
    sma200 = T.sma(closes, 200)
    return {"last": last, "ret_1m": ret(21), "ret_3m": ret(63), "ret_6m": ret(126), "ret_1y": ret(252),
            "vol_ann": vol * math.sqrt(365 if step_days == 365 else 252) * 100, "max_dd_1y": mdd * 100,
            "hi_52w": max(b["h"] for b in bars[-252:]), "lo_52w": min(b["l"] for b in bars[-252:]),
            "vs_sma200": (last / sma200 - 1) * 100 if sma200 else None}


def show_profile(title, pr, cur):
    def f(x):
        return "sin dato" if x is None else "%+.1f%%" % x
    print("  %s (%s): último %s" % (title, cur, T.price_str(pr["last"])))
    print("    Rendimiento 1m %s · 3m %s · 6m %s · 1a %s" % (f(pr["ret_1m"]), f(pr["ret_3m"]), f(pr["ret_6m"]), f(pr["ret_1y"])))
    print("    Volatilidad anual (60 ruedas) %.1f%% · Caída máx. 1a %.1f%% · vs SMA200 %s" % (
        pr["vol_ann"], pr["max_dd_1y"], f(pr["vs_sma200"])))
    print("    Rango 52 semanas %s - %s" % (T.price_str(pr["lo_52w"]), T.price_str(pr["hi_52w"])))


def coingecko(sym):
    base = sym.upper().replace("-USD", "").replace("USDT", "")
    q = json.loads(T.http_get("https://api.coingecko.com/api/v3/search?" + urllib.parse.urlencode({"query": base})).decode())
    coins = [c for c in q.get("coins", []) if c.get("symbol", "").upper() == base]
    if not coins:
        return None
    cid = coins[0]["id"]
    d = json.loads(T.http_get("https://api.coingecko.com/api/v3/coins/%s?localization=false&tickers=false"
                              "&community_data=false&developer_data=false" % cid).decode())
    md = d.get("market_data", {})
    return {"id": cid, "name": d.get("name"), "rank": d.get("market_cap_rank"),
            "market_cap_usd": (md.get("market_cap") or {}).get("usd"),
            "volume_24h_usd": (md.get("total_volume") or {}).get("usd"),
            "circulating": md.get("circulating_supply"), "total": md.get("total_supply"),
            "max": md.get("max_supply"), "ath_usd": (md.get("ath") or {}).get("usd"),
            "ath_date": ((md.get("ath_date") or {}).get("usd") or "")[:10]}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Analista multimercado")
    T.add_common(ap)
    ap.add_argument("symbol")
    ap.add_argument("--underlying", help="subyacente de un CEDEAR si difiere del ticker (ej BRKB -> BRK-B)")
    ap.add_argument("--coingecko", action="store_true")
    ap.add_argument("--no-sec", action="store_true")
    ap.add_argument("--quarters", type=int, default=6)
    a = ap.parse_args(argv)
    cfg = T.load_config()
    try:
        s, k, p = T.load_symbol(a.symbol, a, "1d", "5y", cfg)
    except LookupError as e:
        T.die(str(e))
    cur = s.currency or p.get("currency")
    name = s.meta.get("longName") or s.meta.get("shortName") or s.symbol
    print("%s · %s · %s (%s)" % (s.symbol, name, p.get("name"), k))
    pr = profile(s.bars, 365 if k == "crypto" else 1)
    if not pr:
        T.die("Pocas velas para el perfil.")
    show_profile("Precio", pr, "USD")
    if s.meta.get("usd_note"):
        print("    (%s)" % s.meta["usd_note"])
    under = None
    if k == "us" and s.meta.get("instrumentType") == "EQUITY":
        under = s.symbol
    elif k == "byma" and a.underlying:
        under = a.underlying.upper()
    elif k == "byma":
        print("  Si es un CEDEAR, pasá --underlying TICKER para leer los balances del subyacente.")
    if under and a.no_sec:
        pass
    elif under:
        ua = cfg.get("sec_user_agent") or os.environ.get("SEC_USER_AGENT")
        if not ua:
            print("  Balances (SEC): falta tu nombre y email en sec_user_agent de trader/config.json. La SEC lo exige.")
        else:
            print("\n  Balances de %s (SEC EDGAR, facts.py):" % under)
            env = dict(os.environ, SEC_USER_AGENT=ua)
            r = subprocess.run([sys.executable, os.path.join(HERE, "facts.py"), under.replace("-", "."),
                                "--quarters", str(a.quarters)], capture_output=True, text=True, env=env)
            print("\n".join("    " + ln for ln in (r.stdout or r.stderr).splitlines()))
    elif k == "crypto":
        print("  Cripto: no hay balances. Lo que importa es oferta, emisión, desbloqueos, actividad de la red y liquidez.")
        if a.coingecko:
            try:
                cg = coingecko(s.symbol)
                if cg:
                    print("  CoinGecko: %s, ranking #%s, capitalización %s USD, volumen 24h %s USD" % (
                        cg["name"], cg["rank"], T.money(cg["market_cap_usd"]), T.money(cg["volume_24h_usd"])))
                    print("    Oferta circulante %s · total %s · máxima %s · máximo histórico %s USD (%s)" % (
                        T.money(cg["circulating"]), T.money(cg["total"]),
                        T.money(cg["max"]) if cg["max"] else "sin tope", T.price_str(cg["ath_usd"]), cg["ath_date"]))
                else:
                    print("  CoinGecko no encontró %s." % s.symbol)
            except Exception as e:  # noqa: BLE001
                print("  CoinGecko no respondió (%s)." % str(e)[:80])
    elif k in FILINGS:
        print("  Balances: este paquete no los descarga para %s. Fuente oficial: %s." % (p.get("name"), FILINGS[k]))
    elif k in ("forex", "futures"):
        print("  %s: sin balances. Mirá calendario macro, tasas, posicionamiento (COT) y estacionalidad." % p.get("name"))
    print("\nDatos gratuitos y con demora. Describe lo que pasó; no dice si conviene comprar o vender.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
