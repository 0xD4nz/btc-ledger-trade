# btc-ledger-trade

[![BTC Ledger: Trade 3 Assets, Keep the Most BTC](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/c/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![Rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/0xD4nz/btc-ledger-trade/rank.svg)](https://make.fun/c/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![Reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/0xD4nz/btc-ledger-trade/reward.svg)](https://make.fun/c/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

A disciplined, rules-based trader for the make.fun BTC Ledger bounty
(`btc-ledger/v1`). It starts with 1 BTC of paper money and trades ETH, SOL and
RAY against BTC on 15-minute candles, judging every trade in BTC terms: the
score is the final BTC times one minus the worst drawdown, so the bot trades
rarely, only with a confirmed trend, sizes positions at 25% of total holdings,
and exits fast on a trailing stop or a trend flip. See [STRATEGY.md](STRATEGY.md)
for the full decision rules.

## Run

```sh
python3 main.py
```

The bot reads one JSON candle line per line on stdin and writes exactly one
decision line (`{"action":"hold"}` / `{"action":"buy","pct":N}` /
`{"action":"sell","pct":N}`) on stdout per line, until stdin closes. Python
3.13, standard library only, no network, no files, no randomness.

## Local grade

With the bounty kit unpacked next to this repository:

```sh
node <kit>/cli/makefun.mjs grade-local --kit <kit> --bot . --driver docker
```

Practice-window result (288 steps, 2026-12-01–2026-12-04): score
**1.0218 BTC**, final **1.0363 BTC**, worst drawdown **1.40%**, 8 trades —
against the kit's momentum baseline at 0.6209.
