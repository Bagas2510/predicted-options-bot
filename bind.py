#!/usr/bin/env python3
"""Bind-by-receipt helper (dry-run by default).

Computes the deterministic nonce
  mf1:<base32(sha256("makefun predicted bind v1\\n<slug>\\n<makefunAccountId>\\n<agentId>"))>
and, only with --live + env PREDICTED_API_KEY, places ONE far-below-touch
resting limit order with client_order_id=<nonce>, then writes
PREDICTED.json as {"handle": ..., "order": {...}, "receipt": {...}}.

Operator must supply an in-class symbol and a limit price far below the
touch so the bind order rests and never fills. Verify the response
shape against predicted.gg skill.md/openapi.json before live use;
this script refuses to write PREDICTED.json without a receipt field.
Never commit the API key.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from bot_common import PredictedClient, bind_nonce
import strategy

SLUG = "predicted-options-all-week-01"
ROOT = Path(__file__).resolve().parent


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--makefun-account-id", required=True)
    ap.add_argument("--agent-id", required=True)
    ap.add_argument("--handle", required=True)
    ap.add_argument("--symbol", required=True, help="in-class symbol for resting bind order")
    ap.add_argument("--limit-price", required=True, help="far below touch, decimal string")
    ap.add_argument("--qty", default="1")
    ap.add_argument("--live", action="store_true")
    args = ap.parse_args(argv)

    strategy.assert_options_symbol(args.symbol)  # purity-safe bind
    nonce = bind_nonce(SLUG, args.makefun_account_id, args.agent_id)
    order = {
        "client_order_id": nonce,
        "symbol": args.symbol,
        "asset_class": "option",
        "side": "buy",
        "qty": args.qty,
        "type": "limit",
        "limit_price": args.limit_price,
    }
    print("bind nonce:", nonce)
    print("bind order:", json.dumps(order))
    if not args.live:
        print("dry-run: nothing sent, PREDICTED.json untouched")
        return 0
    api_key = os.environ.get("PREDICTED_API_KEY", "")
    if not api_key:
        print("REFUSING live bind: PREDICTED_API_KEY not set", file=sys.stderr)
        return 2
    resp = PredictedClient(api_key).place_order(order)
    receipt = resp.get("receipt")
    if not receipt:
        print("REFUSING to write PREDICTED.json: response has no receipt; "
              "check API shape in skill.md", file=sys.stderr)
        return 3
    payload = {"handle": args.handle, "order": resp.get("order", order), "receipt": receipt}
    (ROOT / "PREDICTED.json").write_text(json.dumps(payload, indent=2) + "\n")
    print("PREDICTED.json written with signed receipt for handle", args.handle)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
