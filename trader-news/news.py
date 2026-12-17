#!/usr/bin/env python3
"""trader-news: headlines that move an asset, on any market, in its language.

  news.py --tickers GGAL.BA,YPFD.BA --hours 24     # Google News (es-AR) + Yahoo
  news.py --tickers BTC-USD,ETH-USD --hours 12     # cripto
  news.py --tickers AAPL --hours 12 --sec          # + 8-K de la SEC (EE.UU., pide User-Agent)
  news.py --watchlist                              # los hits de trader/watchlist.json
  news.py --query "Banco Central Argentina tasas" --lang es-AR

Sources (free, no key): Yahoo Finance RSS per ticker, Google News RSS search
(language and country follow the market), SEC EDGAR 8-K feed for US tickers.
Each headline is tagged (earnings, deal, regulation, macro, hack...) and the
asset's move today is shown next to it.
"""
import argparse
import datetime as dt
import email.utils
import json
import os
import re
import sys
import time
import urllib.parse
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tm_core as T  # noqa: E402

LANG = {"byma": ("es-419", "AR"), "b3": ("pt-BR", "BR"), "bmv": ("es-419", "MX"), "bme": ("es", "ES"),
        "xetra": ("de", "DE"), "euronext": ("fr", "FR"), "tse": ("ja", "JP"), "hkex": ("en", "HK"),
        "lse": ("en-GB", "GB"), "tsx": ("en-CA", "CA"), "asx": ("en-AU", "AU")}

TAGS = [
    ("balance", r"earnings|results|quarter|guidance|balance|resultados|trimestre|ganancias|lucro|balanço|EPS|revenue|ingresos"),
    ("fusión/compra", r"merger|acquisition|acquire|deal|takeover|fusi[oó]n|adquisici[oó]n|compra de|oferta p[uú]blica|OPA"),
    ("regulación", r"SEC|CNV|CVM|regulat|regulaci|lawsuit|demanda|investigaci|probe|fine|multa|ban|prohib"),
    ("macro", r"Fed|inflation|inflaci|tasas|rates|BCRA|Banco Central|PBI|GDP|d[oó]lar|cepo|riesgo pa[ií]s|bonos|FMI|IMF"),
    ("dividendo", r"dividend|dividendo|recompra|buyback|split"),
    ("calificación", r"upgrade|downgrade|rating|target price|precio objetivo|recomendaci"),
    ("cripto: seguridad", r"hack|exploit|breach|stolen|robo|vulnerab"),
    ("cripto: ETF/listado", r"ETF|listing|listado|delist|approval|aprobaci"),
    ("cripto: red", r"halving|upgrade|fork|mainnet|airdrop|unlock|staking"),
]


def tag(title):
    out = []
    for name, pat in TAGS:
        if re.search(pat, title, re.I):
            out.append(name)
    return out


def parse_rss(raw, source):
    items = []
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        return items
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        pub = it.findtext("pubDate")
        src = it.findtext("source") or source
        ts = None
        if pub:
            try:
                ts = email.utils.parsedate_to_datetime(pub).astimezone(dt.timezone.utc)
            except (TypeError, ValueError):
                ts = None
        items.append({"title": title, "link": link, "time": ts, "source": src})
    return items


def parse_atom(raw, source):
    ns = {"a": "http://www.w3.org/2005/Atom"}
    items = []
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        return items
    for e in root.findall("a:entry", ns):
        title = (e.findtext("a:title", default="", namespaces=ns) or "").strip()
        upd = e.findtext("a:updated", default="", namespaces=ns)
        link_el = e.find("a:link", ns)
        ts = None
        try:
            ts = dt.datetime.fromisoformat(upd.replace("Z", "+00:00")).astimezone(dt.timezone.utc)
        except ValueError:
            pass
        items.append({"title": title, "link": link_el.get("href") if link_el is not None else "",
                      "time": ts, "source": source})
    return items


def yahoo_rss(sym):
    url = "https://feeds.finance.yahoo.com/rss/2.0/headline?" + urllib.parse.urlencode(
        {"s": sym, "region": "US", "lang": "en-US"})
    return parse_rss(T.http_get(url, tries=2), "Yahoo Finance")


def google_rss(query, lang="es-419", country="AR", hours=24):
    when = "%dh" % max(1, hours) if hours < 48 else "%dd" % (hours // 24)
    q = "%s when:%s" % (query, when)
    url = "https://news.google.com/rss/search?" + urllib.parse.urlencode(
        {"q": q, "hl": lang, "gl": country, "ceid": "%s:%s" % (country, lang)})
    return parse_rss(T.http_get(url, tries=2), "Google News")


def sec_8k(sym, ua):
    url = "https://www.sec.gov/cgi-bin/browse-edgar?" + urllib.parse.urlencode(
        {"action": "getcompany", "CIK": sym, "type": "8-K", "dateb": "", "owner": "include",
         "count": "10", "output": "atom"})
    return parse_atom(T.http_get(url, headers={"User-Agent": ua}, tries=2), "SEC 8-K")


def query_for(sym, s, k):
    name = (s.meta.get("longName") or s.meta.get("shortName") or "") if s else ""
    base = sym.split(".")[0].split("=")[0].replace("-USD", "")
    if k == "crypto":
        return name.replace(" USD", "") or base
    if k == "byma" and name:
        return '"%s"' % name.split(" S.A")[0].split(" SA")[0]
    return '"%s" OR %s' % (name, base) if name else base


def move_today(s):
    if not s:
        return None
    p = s.last_price()
    prev = s.bars[-2]["c"] if len(s.bars) >= 2 else s.meta.get("chartPreviousClose")
    if p and prev:
        return (p / prev - 1) * 100
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(description="Noticias multimercado")
    T.add_common(ap)
    ap.add_argument("--tickers")
    ap.add_argument("--watchlist", action="store_true")
    ap.add_argument("--query")
    ap.add_argument("--lang", help="idioma-país para Google News, ej es-AR, pt-BR, en-US")
    ap.add_argument("--hours", type=int, default=24)
    ap.add_argument("--sec", action="store_true")
    ap.add_argument("--max", type=int, default=8)
    ap.add_argument("--offline-rss", help="archivo RSS guardado (pruebas)")
    a = ap.parse_args(argv)
    cfg = T.load_config()
    syms = []
    if a.tickers:
        syms = [T.yahoo_symbol(x, a.market) for x in a.tickers.split(",") if x.strip()]
    if a.watchlist:
        syms += [h["symbol"] for h in (T.read_json(T.tpath("watchlist.json"), {}) or {}).get("hits", [])]
    syms = list(dict.fromkeys(syms))
    if not syms and not a.query:
        T.die("Pasá --tickers, --watchlist o --query.")
    now = T.now_utc(a.now)
    since = now - dt.timedelta(hours=a.hours)
    report, errors = [], []
    jobs = [(x, None) for x in syms] + ([(None, a.query)] if a.query else [])
    for sym, q in jobs:
        items, s, k = [], None, None
        if sym:
            try:
                s = T.fetch(sym, "1d", "5d", a.source, a.offline, cfg)
                k = T.market_of(sym, s.meta, None, a.market)[0]
            except Exception as e:  # noqa: BLE001
                errors.append("%s precio: %s" % (sym, str(e)[:60]))
                k = T.market_of(sym, None, None, a.market)[0]
        lang, country = ("en-US", "US")
        if a.lang:
            lang, country = (a.lang.split("-") + ["US"])[:2]
            lang = "es-419" if lang == "es" and country not in ("ES",) else lang
        elif k in LANG:
            lang, country = LANG[k]
        if a.offline_rss:
            items = parse_rss(open(a.offline_rss, "rb").read(), "offline")
        else:
            if sym and k not in ("forex",):
                try:
                    items += yahoo_rss(sym.replace(".BA", ".BA"))
                except Exception as e:  # noqa: BLE001
                    errors.append("%s Yahoo RSS: %s" % (sym, str(e)[:60]))
            try:
                items += google_rss(q or query_for(sym, s, k), lang, country, a.hours)
            except Exception as e:  # noqa: BLE001
                errors.append("%s Google News: %s" % (sym or q, str(e)[:60]))
            if a.sec and sym and k == "us":
                ua = cfg.get("sec_user_agent") or os.environ.get("SEC_USER_AGENT")
                if not ua:
                    errors.append("SEC: falta sec_user_agent (nombre y email) en trader/config.json")
                else:
                    try:
                        items += sec_8k(sym, ua)
                    except Exception as e:  # noqa: BLE001
                        errors.append("%s SEC: %s" % (sym, str(e)[:60]))
            time.sleep(0.3)
        seen, keep = set(), []
        for it in sorted(items, key=lambda x: x["time"] or since, reverse=True):
            key = re.sub(r"\W+", "", it["title"].lower())[:60]
            if key in seen or (it["time"] and it["time"] < since):
                continue
            seen.add(key)
            it["tags"] = tag(it["title"])
            keep.append(it)
        report.append({"symbol": sym, "query": q, "market": k, "move_today_pct": move_today(s),
                       "items": keep[: a.max]})
    if a.json:
        print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
        return 0
    off = time.localtime().tm_gmtoff
    for r in report:
        mv = r["move_today_pct"]
        print("%s%s" % (r["symbol"] or r["query"], ("  (%+.2f%% hoy)" % mv) if mv is not None else ""))
        if not r["items"]:
            print("  Sin titulares en las últimas %d h." % a.hours)
        for it in r["items"]:
            hh = T.fmt_local(int(it["time"].timestamp()), off, True) if it["time"] else "s/hora"
            print("  %s  %s%s  [%s]" % (hh, it["title"][:140], ("  <" + ", ".join(it["tags"]) + ">") if it["tags"] else "",
                                         it["source"]))
    for e in errors:
        print("  aviso: " + e)
    print("Un titular no es una señal. Leé la nota antes de decidir; las fuentes gratuitas pueden atrasarse.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
