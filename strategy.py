"""Options-only, defined-risk strategy for predicted.gg paper race.

Rules (MPPM gamma=10 rewards steady, small returns; cash floor > 0):
- Long premium only: buy-to-open, sell only to close. No naked shorts,
  no spreads that can owe more than premium paid, 1 contract per order.
- Liquidity/spread filters: tight spread, real volume + open interest,
  7-45 days to expiry, |delta| 0.15-0.45 when supplied, premium <= $5.
- Purity guard: only OCC US-listed option symbols or Deribit-style
  BTC_USDC/ETH_USDC crypto option symbols. Anything else is refused
  before an order payload exists (out_of_class_fills must stay 0).
- Market data is brought by the operator (venue returns no quotes):
  live mode reads a quotes JSON file; dry-run uses MOCK_QUOTES.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from bot_common import RiskState, Tagger

OCC_RE = re.compile(r"^[A-Z][A-Z.]{0,5}\d{6}[CP]\d{8}$")
CRYPTO_OPT_RE = re.compile(r"^(BTC|ETH)_USDC-\d{2}[A-Z]{3}\d{2}-\d+-[CP]$")

MAX_SPREAD_PCT = 0.08
MIN_VOLUME = 100
MIN_OPEN_INTEREST = 100
MIN_DTE, MAX_DTE = 7, 45
MAX_PREMIUM = 5.0
CONTRACT_MULTIPLIER = 100


class PurityError(ValueError):
    pass


def assert_options_symbol(symbol: str) -> None:
    if not (OCC_RE.match(symbol) or CRYPTO_OPT_RE.match(symbol)):
        raise PurityError(f"refusing non-option symbol: {symbol!r}")


@dataclass
class Quote:
    symbol: str
    bid: float
    ask: float
    volume: int = 0
    open_interest: int = 0
    dte: int = 30
    delta: float | None = None

    @property
    def mid(self) -> float:
        return (self.bid + self.ask) / 2

    @property
    def spread_pct(self) -> float:
        return (self.ask - self.bid) / self.mid if self.mid > 0 else 1.0


def passes_filters(q: Quote) -> tuple[bool, str]:
    assert_options_symbol(q.symbol)
    if q.bid <= 0 or q.ask <= q.bid:
        return False, "no two-sided market"
    if q.spread_pct > MAX_SPREAD_PCT:
        return False, f"spread {q.spread_pct:.1%} > {MAX_SPREAD_PCT:.0%}"
    if q.volume < MIN_VOLUME or q.open_interest < MIN_OPEN_INTEREST:
        return False, "illiquid (volume/open interest)"
    if not (MIN_DTE <= q.dte <= MAX_DTE):
        return False, f"dte {q.dte} outside {MIN_DTE}-{MAX_DTE}"
    if q.mid > MAX_PREMIUM:
        return False, f"premium {q.mid:.2f} > {MAX_PREMIUM:.2f}"
    if q.delta is not None and not (0.15 <= abs(q.delta) <= 0.45):
        return False, f"|delta| {abs(q.delta):.2f} outside 0.15-0.45"
    return True, "ok"


def build_order(q: Quote, tagger: Tagger, side: str = "buy",
                closing: bool = False) -> dict:
    assert_options_symbol(q.symbol)
    if side == "sell" and not closing:
        raise PurityError("naked/short option sale refused (defined-risk only)")
    if side not in ("buy", "sell"):
        raise ValueError(side)
    limit = round(q.mid, 2)
    return {
        "client_order_id": tagger.next(),
        "symbol": q.symbol,
        "asset_class": "option",
        "side": side,
        "qty": "1",  # decimal string, 1 contract
        "type": "limit",
        "limit_price": f"{limit:.2f}",
    }


def generate_orders(quotes: list[Quote], tagger: Tagger,
                    risk: RiskState) -> list[dict]:
    """Cheapest qualifying premium first; stop at risk caps."""
    orders: list[dict] = []
    candidates = []
    for q in quotes:
        ok, _ = passes_filters(q)  # raises PurityError on out-of-class
        if ok:
            candidates.append(q)
    for q in sorted(candidates, key=lambda x: x.mid):
        notional = q.mid * CONTRACT_MULTIPLIER
        ok, _ = risk.approve(notional)
        if not ok:
            continue
        orders.append(build_order(q, tagger))
        risk.record_order()
        risk.open_positions += 1
        if risk.halted:
            break
    return orders


MOCK_QUOTES = [
    Quote("SPY270115C00600000", 2.40, 2.50, volume=5000, open_interest=9000, dte=18, delta=0.32),
    Quote("QQQ270115P00500000", 1.80, 1.90, volume=3000, open_interest=7000, dte=18, delta=-0.28),
    Quote("AAPL270115C00260000", 0.90, 1.40, volume=50, open_interest=80, dte=18, delta=0.20),  # illiquid/wide
    Quote("BTC_USDC-15JAN27-100000-C", 0.020, 0.021, volume=500, open_interest=800, dte=18, delta=0.30),
]
