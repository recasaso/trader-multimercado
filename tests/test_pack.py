"""Pruebas offline del paquete, con velas reales guardadas el 2026-12-17.
    python3 -m unittest discover -s tests -v
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FX = os.path.join(ROOT, "tests", "fixtures")
sys.path.insert(0, os.path.join(ROOT, "core"))
import tm_core as T  # noqa: E402


def dump(obj, path):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh)


def load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def run(skill, script, *args, trader=None, ok=(0, 1)):
    env = dict(os.environ, TRADER_DIR=trader or tempfile.mkdtemp())
    p = subprocess.run([sys.executable, os.path.join(ROOT, skill, script)] + list(args),
                       capture_output=True, text=True, env=env, cwd=env["TRADER_DIR"])
    if p.returncode not in ok:
        raise AssertionError("%s %s -> %d\n%s\n%s" % (script, args, p.returncode, p.stdout, p.stderr))
    return p


class Core(unittest.TestCase):
    def test_markets(self):
        self.assertEqual(T.market_of("GGAL.BA")[0], "byma")
        self.assertEqual(T.market_of("PETR4.SA")[0], "b3")
        self.assertEqual(T.market_of("BTCUSDT")[0], "crypto")
        self.assertEqual(T.market_of("ES=F")[0], "futures")
        self.assertEqual(T.market_of("EURUSD=X")[0], "forex")
        self.assertEqual(T.market_of("AAPL")[0], "us")
        self.assertEqual(T.market_of("X", {"instrumentType": "CRYPTOCURRENCY"})[0], "crypto")
        self.assertEqual(T.yahoo_symbol("ggal", "byma"), "GGAL.BA")
        self.assertEqual(T.yahoo_symbol("BTC", "crypto"), "BTC-USD")

    def test_rounding(self):
        self.assertEqual(T.round_to_tick(358.325, 0.01, "down"), 358.32)
        self.assertEqual(T.round_to_tick(1234.567, 1, "down"), 1234)
        self.assertEqual(T.floor_step(0.027789, 0.0001), 0.0277)
        self.assertEqual(T.floor_step(257, 100), 200)

    def test_sessions_from_data(self):
        s = T.fetch_yahoo("AAPL", "5m", offline=os.path.join(FX, "AAPL_5m.json.gz"))
        full = [x for x in s.by_session() if len(x[1]) == s.expected_bars(x[0])]
        self.assertGreaterEqual(len(full), 55)
        self.assertEqual(s.expected_bars(full[0][0]), 78)          # 6.5 h de 5m
        g = T.fetch_yahoo("GGAL.BA", "5m", offline=os.path.join(FX, "GGAL.BA_5m.json.gz"))
        self.assertEqual(g.expected_bars(g.sessions[-1]), 72)       # 6 h de 5m
        b = T.fetch_yahoo("BTC-USD", "5m", offline=os.path.join(FX, "BTC-USD_5m.json.gz"))
        self.assertEqual(b.expected_bars(b.sessions[-2]), 288)      # 24 h

    def test_indicators(self):
        r = T.rsi_series([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16], 14)
        self.assertEqual(r[-1], 100.0)
        bars = [{"h": 11, "l": 9, "c": 10}] * 20
        self.assertAlmostEqual(T.atr(bars, 14), 2.0)

    def test_usd_conversion_offline(self):
        cfg = dict(T.DEFAULT_CONFIG, fx={"manual": {"ARS": 1500}})
        g = T.fetch("GGAL.BA", "1d", offline=os.path.join(FX, "GGAL.BA_1d.json.gz"), config=cfg)
        raw = T.fetch_yahoo("GGAL.BA", "1d", offline=os.path.join(FX, "GGAL.BA_1d.json.gz"))
        self.assertEqual(g.currency, "USD")
        self.assertAlmostEqual(g.bars[-1]["c"], raw.bars[-1]["c"] / 1500)
        a = T.fetch("AAPL", "1d", offline=os.path.join(FX, "AAPL_1d.json.gz"))
        self.assertIs(a.meta.get("usd_note"), None)


class Flow(unittest.TestCase):
    def setUp(self):
        self.tr = tempfile.mkdtemp()
        cfg = dict(T.DEFAULT_CONFIG)
        cfg.update(fx={"manual": {"ARS": 1500}}, fees_pct=0.5,
                   min_reward_risk=1.5)
        dump(cfg, os.path.join(self.tr, "config.json"))

    def test_entry_orb_replay(self):
        p = run("trader-entry", "entry.py", "watch", "AAPL", "--offline", FX, "--now", "2026-12-16 14:30Z",
                trader=self.tr)
        self.assertIn("DISPARÓ", p.stdout)
        e = load(os.path.join(self.tr, "entry.json"))
        self.assertEqual(e["status"], "triggered")
        self.assertAlmostEqual(e["or_high"], 326.65, places=2)

    def test_full_chain_ars(self):
        run("trader-exit", "exit.py", "plan", "--symbol", "GGAL.BA", "--entry", "3.55", "--stop", "pct:4",
            "--target", "2R", "--interval", "1d", "--offline", FX, "--write", trader=self.tr)
        plan = load(os.path.join(self.tr, "plan.json"))
        self.assertEqual(plan["stop"], 3.40)
        self.assertEqual(plan["currency"], "USD")
        self.assertEqual(plan["market"], "byma")
        p = run("trader-budget", "size.py", "--write", trader=self.tr)
        o = load(os.path.join(self.tr, "orders.json"))["orders"][0]
        self.assertEqual(o["qty"], 270)    # 50 USD / (0.15 + 0.5% x (3.55 + 3.40))
        self.assertLessEqual(o["max_loss_base"], 50)
        self.assertNotIn("ARS", p.stdout)
        p = run("trader-risk", "check.py", "--now", "2026-12-17 15:00Z", trader=self.tr)
        self.assertIn("PASS", p.stdout)
        p = run("trader-ticket", "ticket.py", "show", trader=self.tr)
        self.assertIn("COMPRA 270 GGAL.BA", p.stdout)

    def test_crypto_cap_and_rr_block(self):
        run("trader-exit", "exit.py", "plan", "--symbol", "BTC-USD", "--entry", "45000", "--stop", "pct:3",
            "--target", "1R", "--interval", "1d", "--offline", FX, "--write", trader=self.tr)
        run("trader-budget", "size.py", "--write", trader=self.tr)
        o = load(os.path.join(self.tr, "orders.json"))["orders"][0]
        self.assertEqual(o["binding_limit"], "tope cripto")
        p = run("trader-risk", "check.py", "--now", "2026-12-17 15:00Z", trader=self.tr)
        self.assertIn("BLOCK", p.stdout)
        self.assertIn("reward:risk", p.stdout)

    def test_futures_need_leverage(self):
        run("trader-exit", "exit.py", "plan", "--symbol", "ES=F", "--entry", "7190", "--stop", "price:7180",
            "--target", "2R", "--style", "swing", "--offline", FX, "--write", trader=self.tr)
        cfg = load(os.path.join(self.tr, "config.json"))
        cfg.update(max_loss_per_trade=600, max_order=1e6, max_position_pct=100000, budget=1e6, fees_pct=0)
        dump(cfg, os.path.join(self.tr, "config.json"))
        run("trader-budget", "size.py", "--write", trader=self.tr)
        o = load(os.path.join(self.tr, "orders.json"))["orders"][0]
        self.assertEqual(o["multiplier"], 50)
        self.assertEqual(o["qty"], 1)
        p = run("trader-risk", "check.py", "--now", "2026-12-17 15:00Z", trader=self.tr)
        self.assertIn("apalancamiento", p.stdout)

    def test_timemachine_deterministic(self):
        args = ("run", "--symbol", "AAPL", "--entry", "326.68", "--stop", "324.92", "--target", "330.20",
                "--interval", "5m", "--offline", FX, "--replays", "2000", "--json")
        a = json.loads(run("trader-timemachine", "timemachine.py", *args, trader=self.tr).stdout)
        b = json.loads(run("trader-timemachine", "timemachine.py", *args, trader=self.tr).stdout)
        self.assertEqual(a["mc"], b["mc"])
        tot = a["mc"]["target_first"] + a["mc"]["stop_first"] + a["mc"]["neither"]
        self.assertAlmostEqual(tot, 100.0)

    def test_timemachine_swing_crypto_history(self):
        p = run("trader-timemachine", "timemachine.py", "run", "--symbol", "BTC-USD", "--entry", "45000",
                "--stop", "43650", "--target", "47700", "--interval", "1d", "--setup", "breakout_20d",
                "--offline", FX, "--replays", "1000", trader=self.tr)
        self.assertIn("Historial real", p.stdout)

    def test_scanner_daily_offline(self):
        p = run("trader-scanner", "scan.py", "daily", "--symbols", "AAPL,BTC-USD,GGAL.BA", "--offline", FX,
                "--now", "2026-12-17 22:00Z", "--json", trader=self.tr)
        doc = json.loads(p.stdout)
        self.assertEqual(doc["scanned"], 3)
        self.assertEqual(doc["failed"], [])

    def test_exit_refuses_bad_stop(self):
        p = run("trader-exit", "exit.py", "plan", "--symbol", "AAPL", "--entry", "100", "--stop", "price:101",
                "--offline", FX, trader=self.tr, ok=(1,))
        self.assertIn("NO:", p.stdout)

    def test_no_broker_anywhere(self):
        for d in os.listdir(ROOT):
            if not d.startswith("trader-"):
                continue
            for f in os.listdir(os.path.join(ROOT, d)):
                if f.endswith(".py") and f not in ("ptr.py", "facts.py"):
                    with open(os.path.join(ROOT, d, f), encoding="utf-8") as fh:
                        src = fh.read().lower()
                    for bad in ("alpaca", "place_order", "api_key", "apikey", "secret"):
                        self.assertNotIn(bad, src, "%s/%s menciona %s" % (d, f, bad))


if __name__ == "__main__":
    unittest.main()
