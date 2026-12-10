# STRATEGY.md — how btc-ledger-trade decides

## Goal

Keep the most BTC. The score is `final BTC × (1 − worst drawdown)`, so a trade
must earn more BTC than the 0.3% fee it pays *and* the drawdown it risks. The
bot is therefore deliberately picky: few trades, only with the trend, modest
size, fast exits. On the practice window it made 8 trades in 288 steps.

## Per-asset state

For each of ETH, SOL, RAY the bot keeps the history of closes (pBTC integers),
the quantity it holds, any order waiting to fill, and the best close since
entry. It also mirrors its own ledger — BTC balance, quantities, pending fills
— so it always knows its total holdings `E` (BTC + positions at latest closes)
and never asks for BTC it does not have. All price comparisons are exact
integer arithmetic; no float ever touches a price.

## Entry (only when not holding the asset)

All of these must hold:

1. **Warm-up:** at least 48 closes seen (12h).
2. **Trend:** the mean of the last 8 closes is above the mean of the last 48
   closes (2h mean above 12h mean).
3. **Momentum:** the close is at least **200bp** above the close 24 candles
   (6h) ago.
4. **Capacity:** fewer than 2 positions open.
5. **Affordability:** spending 25% of total holdings does not exceed the BTC
   balance minus other buys still waiting to fill.

Then it buys **25% of total holdings**. No cross-asset leader filter: the
entry bar is strict enough on its own, and in a broad alt rally two positions
beat one.

## Exit (only when holding the asset)

Sell the whole position (`pct: 100`) as soon as any of these fires:

1. **Trailing stop:** the close falls **250bp** below the best close since entry.
2. **Trend flip:** the 8-candle mean falls under the 48-candle mean.
3. **Momentum death:** the 6h momentum falls under **−100bp**.

## Fills and gaps

An order fills at the asset's next candle open. The bot settles each pending
order when that asset's next line arrives: if the line closes exactly one step
after the decision, the fill is applied at that candle's open (0.3% fee); if a
step was skipped, the order was rejected and nothing changed. Orders on the
last step never fill, so the bot simply holds whatever the mirror says it holds.

## Why these numbers

Swept 11,664 parameter combinations on the practice window (2026-12-01–
2026-12-04), then re-checked the finalists on three stressed copies of it:
time-reversed, sign-flipped (a bear mirror), and block-shuffled (choppy). The
winning family is slow and picky — 6h momentum, a 2% entry bar, a 2.5%
trailing stop, 25% sizing. It gives up ~1% on a clean uptrend to buy ~3–4% of
protection when the window turns or chops.

Practice-window result: score **1.0218 BTC**, final **1.0363 BTC**, worst
drawdown **1.40%**, 8 trades, 0 rejected orders. The kit's momentum baseline
scores 0.6209 on the same window (440 trades, 21.2% drawdown).

## Determinism

No randomness, no clock, no network, no files. The same input lines always
produce the same output lines, so the two grading runs agree.
