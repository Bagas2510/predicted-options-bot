import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bot_common import RiskLimits, RiskState, Tagger, bind_nonce
import strategy


class Tagging(unittest.TestCase):
    def test_format_and_sequence(self):
        t = Tagger("a1b2c3d4")
        self.assertEqual(t.next(), "mf1.a1b2c3d4.1")
        self.assertEqual(t.next(), "mf1.a1b2c3d4.2")

    def test_bad_commit8(self):
        with self.assertRaises(ValueError):
            Tagger("xyz")

    def test_bind_nonce(self):
        n = bind_nonce("predicted-options-all-week-01", "acct1", "agt_1")
        self.assertRegex(n, r"^mf1:[a-z2-7]{40}$")
        self.assertEqual(n, bind_nonce("predicted-options-all-week-01", "acct1", "agt_1"))
        self.assertNotEqual(n, bind_nonce("predicted-forex-week-01", "acct1", "agt_1"))


class Purity(unittest.TestCase):
    def test_accepts_occ_and_crypto_option(self):
        strategy.assert_options_symbol("SPY270115C00600000")
        strategy.assert_options_symbol("BTC_USDC-15JAN27-100000-C")

    def test_refuses_out_of_class(self):
        for s in ("SPY", "BTC-USD", "EUR-USD", "KXFEDDECISION-26DEC-H25"):
            with self.assertRaises(strategy.PurityError):
                strategy.assert_options_symbol(s)

    def test_no_naked_short(self):
        q = strategy.MOCK_QUOTES[0]
        with self.assertRaises(strategy.PurityError):
            strategy.build_order(q, Tagger("a1b2c3d4"), side="sell", closing=False)
        o = strategy.build_order(q, Tagger("a1b2c3d4"), side="sell", closing=True)
        self.assertEqual(o["asset_class"], "option")


class RiskAndDryRun(unittest.TestCase):
    def test_daily_loss_halt(self):
        r = RiskState(RiskLimits(max_daily_loss_usd=150))
        r.daily_pnl_usd = -150
        self.assertTrue(r.halted)
        orders = strategy.generate_orders(strategy.MOCK_QUOTES, Tagger("a1b2c3d4"), r)
        self.assertEqual(orders, [])

    def test_order_cap_and_position_cap(self):
        r = RiskState(RiskLimits(max_orders_per_day=1, max_open_positions=3))
        orders = strategy.generate_orders(strategy.MOCK_QUOTES, Tagger("a1b2c3d4"), r)
        self.assertEqual(len(orders), 1)

    def test_dry_run_generation_tagged_and_filtered(self):
        r = RiskState()
        orders = strategy.generate_orders(strategy.MOCK_QUOTES, Tagger("deadbeef"), r)
        self.assertGreaterEqual(len(orders), 2)
        for i, o in enumerate(orders, 1):
            self.assertEqual(o["client_order_id"], f"mf1.deadbeef.{i}")
            self.assertEqual(o["asset_class"], "option")
            self.assertIsInstance(o["qty"], str)
        symbols = {o["symbol"] for o in orders}
        self.assertNotIn("AAPL270115C00260000", symbols)  # illiquid/wide filtered


if __name__ == "__main__":
    unittest.main()
