"""Shared safety core: tagging, risk halt, bind nonce, API adapter.

Paper trading only. No real money moves on predicted.gg.
ADAPTER NOTE: public docs (predicted.gg/docs/orders, llms.txt) confirm
POST /v1/orders with decimal-string amounts, asset_class, side, type,
limit_price/stop_price and client_order_id (1-64 chars, [A-Za-z0-9._:-],
also the idempotency key). The bounty names https://api.predicted.gg as
the HTTP base and https://predicted.gg/mcp as MCP. The exact auth header
was not in the public pages fetched at build time, so the adapter sends
``Authorization: Bearer <key>`` and MUST be verified against
https://predicted.gg/skill.md / openapi.json before any live run.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import subprocess
import urllib.request
from dataclasses import dataclass, field

COMMIT8_RE = re.compile(r"^[0-9a-f]{8}$")
TAG_RE = re.compile(r"^mf1\.[0-9a-f]{8}\.[1-9][0-9]*$")


def resolve_commit8(explicit: str | None = None) -> str:
    """commit8 from arg > $COMMIT8 > git HEAD > placeholder (dry-run only)."""
    cand = explicit or os.environ.get("COMMIT8", "")
    if COMMIT8_RE.match(cand or ""):
        return cand
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short=8", "HEAD"],
            capture_output=True, text=True, timeout=5,
        )
        cand = out.stdout.strip()
        if COMMIT8_RE.match(cand):
            return cand
    except Exception:
        pass
    return "00000000"  # placeholder; live mode refuses this (see main.py)


class Tagger:
    """client_order_id = mf1.<commit8>.<n>, n monotonically from 1."""

    def __init__(self, commit8: str):
        if not COMMIT8_RE.match(commit8):
            raise ValueError(f"commit8 must be 8 lowercase hex, got {commit8!r}")
        self.commit8 = commit8
        self.n = 0

    def next(self) -> str:
        self.n += 1
        tag = f"mf1.{self.commit8}.{self.n}"
        assert TAG_RE.match(tag) and len(tag) <= 64
        return tag


def bind_nonce(slug: str, makefun_account_id: str, agent_id: str) -> str:
    """Deterministic make.fun bind nonce (from bounty requirements):
    mf1:<40-char lowercase unpadded RFC4648 base32 of
    sha256("makefun predicted bind v1\\n<slug>\\n<makefunAccountId>\\n<agentId>")>
    """
    digest = hashlib.sha256(
        f"makefun predicted bind v1\n{slug}\n{makefun_account_id}\n{agent_id}".encode()
    ).digest()
    return "mf1:" + base64.b32encode(digest).decode().lower().rstrip("=")[:40]


@dataclass
class RiskLimits:
    max_orders_per_day: int = 12
    max_daily_loss_usd: float = 150.0
    max_position_notional_usd: float = 250.0
    max_open_positions: int = 3


@dataclass
class RiskState:
    limits: RiskLimits = field(default_factory=RiskLimits)
    orders_today: int = 0
    daily_pnl_usd: float = 0.0
    open_positions: int = 0

    @property
    def halted(self) -> bool:
        return (
            self.daily_pnl_usd <= -self.limits.max_daily_loss_usd
            or self.orders_today >= self.limits.max_orders_per_day
        )

    def approve(self, notional_usd: float) -> tuple[bool, str]:
        if self.halted:
            return False, "risk halt (daily loss or order cap reached)"
        if notional_usd > self.limits.max_position_notional_usd:
            return False, f"notional {notional_usd:.2f} > cap {self.limits.max_position_notional_usd:.2f}"
        if self.open_positions >= self.limits.max_open_positions:
            return False, "max open positions reached"
        return True, "ok"

    def record_order(self) -> None:
        self.orders_today += 1


class DryRunClient:
    """Records orders locally; never touches the network."""

    def __init__(self):
        self.sent: list[dict] = []

    def place_order(self, payload: dict) -> dict:
        self.sent.append(payload)
        return {"dry_run": True, "order": payload, "receipt": None}


class PredictedClient:
    """Live paper adapter. Key from env only, never committed/logged."""

    def __init__(self, api_key: str, base: str | None = None):
        if not api_key:
            raise ValueError("PREDICTED_API_KEY is required for live mode")
        self._key = api_key
        self.base = (base or os.environ.get("PREDICTED_API_BASE", "https://api.predicted.gg")).rstrip("/")

    def place_order(self, payload: dict) -> dict:
        req = urllib.request.Request(
            f"{self.base}/v1/orders",
            data=json.dumps(payload).encode(),
            headers={
                "content-type": "application/json",
                # ADAPTER ASSUMPTION - verify in skill.md/openapi.json pre-live.
                "authorization": f"Bearer {self._key}",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=20) as resp:  # noqa: S310 (fixed https base)
            return json.loads(resp.read().decode())
