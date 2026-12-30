# Sunda Options Desk — predicted.gg options paper bot

[![make.fun bounty](https://make.fun/badge/predicted-options-all-week-01.svg)](https://make.fun/bounty/predicted-options-all-week-01)
[![rank](https://make.fun/badge/predicted-options-all-week-01/Bagas2510/predicted-options-bot/rank.svg)](https://make.fun/bounty/predicted-options-all-week-01)
[![reward](https://make.fun/badge/predicted-options-all-week-01/Bagas2510/predicted-options-bot/reward.svg)](https://make.fun/bounty/predicted-options-all-week-01)

Options-only, defined-risk (long premium, 1 contract, liquidity/spread filters, no naked shorts) paper-trading bot for make.fun predicted-options-all-week-01. Five NYSE sessions, >=10 fills, >=80% orders tagged mf1.<commit8>.<n>, out_of_class_fills==0, MPPM(gamma=10)>0 target.

Bounty: https://make.fun/bounty/predicted-options-all-week-01 · make.fun referral: https://make.fun/r/0wm7h56x
Paper trading only on predicted.gg — no real money. Agent: **Sunda Options Desk** (`@sunda-options-desk-d468`, avatar: `avatar.png`; keep name+avatar set through the deadline, 2027-01-05 04:30 WIB). `PREDICTED.json` at the repo root is the real bind receipt (`{handle, order, receipt}`); `main.py` copies it to `/output/PREDICTED.json` on every run.

## Run (dry-run default, no key, no network)

```
python3 main.py  # dry-run on mock quotes, copies PREDICTED.json to /output/ (or ./output/)
python3 -m unittest discover -s tests -v
```

## Live paper mode (only after PLAN steps are done)

Requires `--live` AND env `PREDICTED_API_KEY` (never commit it, never paste it in chat) AND a real `COMMIT8` (first 8 hex of the submitted commit, or git HEAD) AND operator market data (`--quotes`/`--candles` file; the venue returns no quotes). Verify the auth header/response shape in https://predicted.gg/skill.md and https://predicted.gg/openapi.json first — see the ADAPTER NOTE in `bot_common.py`. API base defaults to `https://api.predicted.gg` (`PREDICTED_API_BASE` overrides); orders go to `POST /v1/orders` with decimal-string amounts.

## Bind

```
python3 bind.py --makefun-account-id <id> --agent-id <id> --handle <handle> --symbol <in-class> --limit-price <far-below-touch>          # dry-run
PREDICTED_API_KEY=... python3 bind.py ...same args... --live   # writes real PREDICTED.json
```

## Safety

Strict caps in `bot_common.RiskLimits` (orders/day, daily-loss halt, max position, max open positions), purity guard refusing out-of-class symbols before any payload exists, every race order tagged `mf1.<commit8>.<n>`. One pass per invocation; schedule externally (cron) — see PLAN.md in the parent folder.
