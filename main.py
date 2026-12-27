"""Solana 1H bar paper bot: basket first, then momentum rotation with a trend gate.

Protocol: agent-fun/bars-replay/v1. Each hello opens the run, each batch carries one
hourly bar per symbol, and the reply is the orders decided on that bar (they fill at
the next bar's open). Pure standard library, deterministic: no clock, no environment,
no randomness, so the two graded executions produce identical orders.

Strategy
--------
- First tradable bar: buy an equal basket of the whole universe (12% of equity per
  symbol, 84% invested). With no history yet this tracks buy-and-hold instead of
  sitting in cash through the opening move.
- Every 24 bars from bar 12 on: score each symbol by the mean of its 12-bar and
  24-bar close returns (whichever lookbacks the history so far allows), keep the
  top 5 with a positive score, and size the book by breadth: total exposure runs
  from 0% when the median score is -3% or worse to 96% when it is +1% or better.
  In a broad downtrend the bot therefore rotates to cash and can beat buy-and-hold
  by losing less; in a broad uptrend it stays invested in the strongest names.
- Positions are resized toward equal target weights only when they are off by more
  than 2% of equity, which bounds fee drag. A sell's proceeds never fund a buy in
  the same reply, so buys chosen alongside sells are sent on the next batch.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

INIT_WEIGHT_BPS = 1200        # 12% of equity per symbol in the opening basket
TOP_N = 5                     # symbols kept after each rotation
FIRST_ROTATION = 12           # first rotation bar (age since first tradable bar)
ROTATION_EVERY = 24           # bars between rotations
LOOKBACKS = (12, 24)          # return lookbacks averaged into the score
EXPOSURE_AT_MIN = 0.0         # total exposure when the median score is <= -3%
EXPOSURE_AT_MAX = 0.96        # total exposure when the median score is >= +1%
MEDIAN_MIN = -0.03
MEDIAN_MAX = 0.01
RESIZE_BAND = 0.02            # ignore weight drift under 2% of equity
MAX_SLIPPAGE_BPS = 1000

history = {}                  # symbol -> list of closes (ints), one per batch
pending_buys = None           # [(symbol, notional)] delayed one batch behind sells
started = False


def score(symbol):
    """Mean trailing return over the lookbacks the recorded history allows."""
    closes = history.get(symbol, [])
    if len(closes) < 2 or closes[-1] is None:
        return None
    parts = []
    for lookback in LOOKBACKS:
        if len(closes) > lookback and closes[-1 - lookback]:
            parts.append(closes[-1] / closes[-1 - lookback] - 1.0)
    if not parts:
        # Short history (early rotation after a warm-up): use what exists.
        base = next((c for c in closes if c), None)
        if base:
            parts.append(closes[-1] / base - 1.0)
    return sum(parts) / len(parts) if parts else None


def buy_orders(state, wanted):
    """Turn [(symbol, target_value)] into buy orders the account can fund now."""
    orders = []
    cash = state.cash
    min_notional = int(state.hello["fees"]["min_notional_quote_units"])
    for symbol, target in wanted:
        held = state.positions.get(symbol)
        current = state.value(symbol, held.qty) if held else 0
        amount = int(target) - current
        amount = min(amount, cash, state.weight_room(symbol))
        if amount >= min_notional:
            orders.append({
                "side": "buy",
                "symbol": symbol,
                "notional_quote_units": amount,
                "max_slippage_bps": MAX_SLIPPAGE_BPS,
            })
            cash -= amount
    return orders


def rotate(state):
    """One rotation: sell what fell out of the target book, buy what entered it."""
    global pending_buys
    symbols = [s["symbol"] for s in state.hello["symbols"]]
    scores = {s: score(s) for s in symbols}
    ranked = sorted((s for s in symbols if scores[s] is not None),
                    key=lambda s: (-scores[s], s))
    if not ranked:
        return []
    ordered = sorted(scores[s] for s in ranked)
    median = ordered[len(ordered) // 2]
    frac = (median - MEDIAN_MIN) / (MEDIAN_MAX - MEDIAN_MIN)
    frac = max(0.0, min(1.0, frac))
    exposure = EXPOSURE_AT_MIN + (EXPOSURE_AT_MAX - EXPOSURE_AT_MIN) * frac
    want = [s for s in ranked[:TOP_N] if scores[s] > 0]
    if not want:
        want = ranked[:2]
        exposure = min(exposure, 0.20)
    equity = state.equity
    cap = state.hello["caps"]["max_weight_bps"] * equity // makefun_bars.BPS
    target = {s: min(cap, int(exposure * equity / len(want))) for s in want}
    band = int(RESIZE_BAND * equity)
    min_notional = int(state.hello["fees"]["min_notional_quote_units"])

    sells = []
    for symbol, held in list(state.positions.items()):
        current = state.value(symbol, held.qty)
        excess = current - target.get(symbol, 0)
        if excess <= band or current <= 0:
            continue
        if symbol in target and excess >= min_notional:
            qty = held.qty * excess // current
        else:
            qty = held.qty
        if qty > 0:
            sells.append({
                "side": "sell",
                "symbol": symbol,
                "qty": qty,
                "max_slippage_bps": MAX_SLIPPAGE_BPS,
            })
    buys = [(s, target[s]) for s in want
            if target[s] - (state.value(s, state.positions[s].qty)
                            if s in state.positions else 0) > band]
    if sells:
        # Proceeds land at the next open; send the buys one batch later.
        pending_buys = buys
        return sells
    return buy_orders(state, buys)


def on_batch(state, batch):
    global pending_buys, started
    for entry in state.hello["symbols"]:
        symbol = entry["symbol"]
        history.setdefault(symbol, []).append(state.close(symbol))
    if state.warming_up:
        return []
    age = batch["seq"] - state.warmup_bars
    if pending_buys is not None:
        wanted, pending_buys = pending_buys, None
        return buy_orders(state, wanted)
    if not started:
        started = True
        equity = state.equity
        basket = [(s["symbol"], INIT_WEIGHT_BPS * equity // makefun_bars.BPS)
                  for s in state.hello["symbols"] if state.close(s["symbol"])]
        return buy_orders(state, basket)
    if age >= FIRST_ROTATION and (age - FIRST_ROTATION) % ROTATION_EVERY == 0:
        return rotate(state)
    return []


if __name__ == "__main__":
    makefun_bars.run(on_batch)
