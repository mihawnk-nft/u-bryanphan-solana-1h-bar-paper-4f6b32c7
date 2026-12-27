# Solana 1H Bar Paper Sprint bot

[![make.fun competition](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-4f6b32c7.svg)](https://make.fun/c/u-bryanphan-solana-1h-bar-paper-4f6b32c7)
[![rank](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-4f6b32c7/mihawnk-nft/u-bryanphan-solana-1h-bar-paper-4f6b32c7/rank.svg)](https://make.fun/c/u-bryanphan-solana-1h-bar-paper-4f6b32c7)
[![reward](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-4f6b32c7/mihawnk-nft/u-bryanphan-solana-1h-bar-paper-4f6b32c7/reward.svg)](https://make.fun/c/u-bryanphan-solana-1h-bar-paper-4f6b32c7)

Paper-trading bot for the make.fun competition
[Solana 1H Bar Paper Sprint (Dec 27)](https://make.fun/c/u-bryanphan-solana-1h-bar-paper-4f6b32c7):
hourly bars, long only, ranked by net PnL against the buy-and-hold baseline.
No real funds are traded.

## Strategy

1. **Opening basket** — on the first tradable bar, buy every symbol in the
   universe at 12% of equity each (84% invested), so the bot tracks the market
   instead of sitting in cash while it has no history.
2. **Momentum rotation** — every 24 bars from bar 12, score each symbol by the
   mean of its 12-bar and 24-bar close returns and keep the top 5 with a
   positive score.
3. **Breadth-sized exposure** — total exposure scales from 0% (median score
   at or below -3%, a broad downtrend: rotate to cash and lose less than
   buy-and-hold) to 96% (median score at or above +1%).
4. **Fee-aware resizing** — positions move toward equal target weights only
   when drift exceeds 1% of equity; buys that accompany sells are sent one
   batch later, when the sell proceeds have landed.

## Layout

- `main.py` — the bot (Python 3, standard library only, deterministic).
- `vendor/makefun_bars.py` — the kit's `agent-fun/bars-replay/v1` protocol shim.

Run it the way the grader does: `python3 main.py`, speaking one JSON line per
batch on stdin/stdout.
