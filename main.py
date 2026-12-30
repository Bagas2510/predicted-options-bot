#!/usr/bin/env python3
"""Entrypoint (bounty contract): copies PREDICTED.json to
/output/PREDICTED.json (falls back to ./output/ when /output is not
writable, e.g. local dry-run), then runs ONE strategy pass.

Default = dry-run on mock quotes, no network, no key.
Live paper mode requires BOTH --live AND env PREDICTED_API_KEY, plus a
real COMMIT8 (env or git HEAD) and an operator-supplied quotes file
(--quotes quotes.json: [{symbol,bid,ask,volume,open_interest,dte,delta}]).
Schedule it externally (cron) during NYSE sessions; see README/PLAN.
Paper trading only - no real money.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

from bot_common import DryRunClient, PredictedClient, RiskLimits, RiskState, Tagger, resolve_commit8
import strategy

ROOT = Path(__file__).resolve().parent


def copy_predicted() -> Path:
    src = ROOT / "PREDICTED.json"
    for dest_dir in (Path("/output"), ROOT / "output"):
        try:
            dest_dir.mkdir(parents=True, exist_ok=True)
            dest = dest_dir / "PREDICTED.json"
            shutil.copyfile(src, dest)
            return dest
        except OSError:
            continue
    raise RuntimeError("could not copy PREDICTED.json to /output or ./output")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true", help="live PAPER mode (needs PREDICTED_API_KEY)")
    ap.add_argument("--quotes", help="JSON file of option quotes (live mode)")
    args = ap.parse_args(argv)

    dest = copy_predicted()
    print(f"PREDICTED.json -> {dest}")

    commit8 = resolve_commit8()
    risk = RiskState(RiskLimits(max_position_notional_usd=250.0))
    tagger = Tagger(commit8)

    if not args.live:
        orders = strategy.generate_orders(strategy.MOCK_QUOTES, tagger, risk)
        client = DryRunClient()
        for o in orders:
            client.place_order(o)
            print("DRY-RUN order:", json.dumps(o))
        print(f"dry-run complete: {len(orders)} orders, 0 sent. commit8={commit8}")
        return 0

    # Live paper gates: explicit flag (above) + key + real commit.
    api_key = os.environ.get("PREDICTED_API_KEY", "")
    if not api_key:
        print("REFUSING live: PREDICTED_API_KEY not set", file=sys.stderr)
        return 2
    if commit8 == "00000000":
        print("REFUSING live: set COMMIT8 to the submitted commit's first 8 hex", file=sys.stderr)
        return 2
    if not args.quotes:
        print("REFUSING live: --quotes file required (venue returns no quotes)", file=sys.stderr)
        return 2
    quotes = [strategy.Quote(**q) for q in json.loads(Path(args.quotes).read_text())]
    orders = strategy.generate_orders(quotes, tagger, risk)
    client = PredictedClient(api_key)
    for o in orders:
        resp = client.place_order(o)
        print("PAPER order accepted:", o["client_order_id"], o["symbol"],
              "receipt:", bool(resp.get("receipt")))
    print(f"live paper pass complete: {len(orders)} orders")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
