# btc-ledger-trade: a disciplined, rules-based BTC-ledger trader (agent-fun/btc-ledger/v1).
#
# The bot starts with 1 BTC of paper money and trades ETH, SOL and RAY against BTC on
# 15-minute candles. Every decision is judged in BTC terms: the score is the final BTC
# times one minus the worst drawdown, so a trade is only worth taking when the expected
# BTC gain beats both the 0.3% fee and the drawdown it risks. The bot therefore trades
# rarely, only with the trend, sizes positions modestly, and exits fast when the trend
# turns or the position slips.
#
# Rules, per asset, all in exact integer arithmetic (prices are pBTC strings; no float
# ever touches a price):
#   * Trend filter: the fast mean of closes sits above the slow mean (uptrend only).
#   * Momentum: the close is at least ENTRY_BPS above the close MOM_N candles ago.
#   * Size: BUY_PCT of total holdings per entry, at most MAX_POS positions at once.
#     No cross-asset leader filter: the entry bar is strict enough on its own, and
#     in a broad alt rally two positions beat one.
#   * Exit: a trailing stop STOP_BPS below the best close since entry, a trend flip
#     (fast mean under slow mean), or momentum falling under EXIT_MOM_BPS. Exits sell
#     the whole position.
#   * The bot mirrors its own ledger (BTC balance, quantities, pending fills) so it
#     never asks for BTC it does not have and always knows its total holdings E.
#   * Deterministic: no randomness, no time, no network, no files. The same lines in
#     always give the same lines out.
#
# The grader runs `python3 -P -s /bot/main.py` with this directory mounted at /bot.

import json
import sys

STEP_MS = 15 * 60_000
PBTC_PER_BTC = 10 ** 12

# --- Strategy parameters (swept over 11,664 configs on the practice window, then
# --- chosen for the best worst case across four regimes: the practice window plus
# --- time-reversed, sign-flipped (bear) and block-shuffled copies of it. The
# --- winning family is slow and picky: 6h momentum, a 2% entry bar, a 2.5%
# --- trailing stop, 25% sizing, at most two positions. It gives up ~1% on a
# --- clean uptrend to buy ~3-4% of protection when the window turns or chops.) ---
FAST_N = 8        # fast mean window, candles (2h)
SLOW_N = 48       # slow mean window, candles (12h)
MOM_N = 24        # momentum lookback, candles (6h)
ENTRY_BPS = 200   # buy only when the close is >= 200bp above the close MOM_N ago
EXIT_MOM_BPS = -100  # sell when momentum falls under -100bp
STOP_BPS = 250    # trailing stop: sell when the close is 250bp under the peak since entry
BUY_PCT = 25      # percent of total holdings per entry
MAX_POS = 2       # at most two open positions at once
LEADER_ONLY = False  # any asset passing the filters may be bought (the entry bar is strict enough)

HOLD = {"action": "hold"}


def _mean(xs):
    return sum(xs) // len(xs)


class AssetState:
    __slots__ = ("closes", "qty", "pending", "peak", "entry_close")

    def __init__(self):
        self.closes = []      # closes seen, oldest first (pBTC ints)
        self.qty = 0          # units held, in 10^-12 units (mirror of the replay)
        self.pending = None   # (side, t decided, amount) of an order waiting to fill
        self.peak = 0         # best close since entry (pBTC)
        self.entry_close = 0  # close at the candle the buy was decided on


class Bot:
    def __init__(self):
        self.btc = PBTC_PER_BTC  # BTC balance mirror, pBTC
        self.assets = {a: AssetState() for a in ("ETH", "SOL", "RAY")}
        self.latest = {}         # asset -> latest close (pBTC)

    # --- ledger mirror -------------------------------------------------
    def equity(self):
        e = self.btc
        for a, st in self.assets.items():
            if st.qty > 0:
                e += (st.qty * self.latest[a]) // PBTC_PER_BTC
        return e

    def _settle_pending(self, asset, t, open_):
        """Apply (or drop) this asset's pending order, which fills at this candle's
        open when this is the very next step, and is rejected when a step was skipped."""
        st = self.assets[asset]
        if st.pending is None:
            return
        side, t_dec, amount = st.pending
        st.pending = None
        if t != t_dec + STEP_MS:
            return  # no candle at the next step: the order never filled
        if side == "buy":
            qty = ((amount * 9970 // 10000) * PBTC_PER_BTC) // open_
            if qty == 0:
                return
            self.btc -= amount
            st.qty += qty
            st.peak = self.latest[asset]
            st.entry_close = self.latest[asset]
        else:  # sell
            gross = (amount * open_) // PBTC_PER_BTC
            self.btc += gross * 9970 // 10000
            st.qty -= amount

    # --- signals (exact integer comparisons, no floats) ----------------
    def _momentum_bps(self, asset):
        """Return of the latest close vs the close MOM_N candles ago, in basis points
        (floored). None when there is not enough history."""
        closes = self.assets[asset].closes
        if len(closes) <= MOM_N:
            return None
        old = closes[-1 - MOM_N]
        return (closes[-1] * 10000) // old - 10000

    def _trend_up(self, asset):
        """Fast mean above slow mean, compared exactly as sum_fast * SLOW_N vs
        sum_slow * FAST_N. None when there is not enough history."""
        closes = self.assets[asset].closes
        if len(closes) < SLOW_N:
            return None
        fast = sum(closes[-FAST_N:])
        slow = sum(closes[-SLOW_N:])
        return fast * SLOW_N > slow * FAST_N

    def _is_leader(self, asset):
        """This asset's momentum is the strongest of the three (ties count)."""
        mom = self._momentum_bps(asset)
        if mom is None:
            return False
        for other in self.assets:
            if other == asset:
                continue
            m = self._momentum_bps(other)
            if m is not None and m > mom:
                return False
        return True

    # --- one decision ---------------------------------------------------
    def decide(self, line):
        try:
            c = json.loads(line)
        except (ValueError, RecursionError):
            return HOLD
        if not isinstance(c, dict):
            return HOLD
        asset, t = c.get("asset"), c.get("t")
        open_, close = c.get("open"), c.get("close")
        if asset not in self.assets or type(t) is not int:
            return HOLD
        if not (isinstance(open_, str) and open_.isascii() and open_.isdigit()
                and isinstance(close, str) and close.isascii() and close.isdigit()):
            return HOLD
        if len(open_) > 20 or len(close) > 20:
            return HOLD
        o, k = int(open_), int(close)
        if o <= 0 or k <= 0:
            return HOLD

        st = self.assets[asset]
        self.latest[asset] = k
        self._settle_pending(asset, t, o)
        st.closes.append(k)

        if st.qty > 0 or (st.pending is not None and st.pending[0] == "buy"):
            # Holding (or a buy on its way in): manage the exit.
            if st.qty > 0:
                if k > st.peak:
                    st.peak = k
                trend = self._trend_up(asset)
                mom = self._momentum_bps(asset)
                stop_hit = k * 10000 < st.peak * (10000 - STOP_BPS)
                trend_flip = trend is False
                mom_dead = mom is not None and mom < EXIT_MOM_BPS
                if stop_hit or trend_flip or mom_dead:
                    if st.pending is None:
                        st.pending = ("sell", t, st.qty)
                        return {"action": "sell", "pct": 100}
            return HOLD

        # Not holding: consider an entry.
        if st.pending is not None:
            return HOLD  # a sell is still on its way out
        if len(st.closes) < SLOW_N:
            return HOLD
        trend = self._trend_up(asset)
        if trend is not True:
            return HOLD
        mom = self._momentum_bps(asset)
        if mom is None or mom < ENTRY_BPS:
            return HOLD
        if LEADER_ONLY and not self._is_leader(asset):
            return HOLD
        open_positions = sum(1 for s in self.assets.values() if s.qty > 0)
        if open_positions >= MAX_POS:
            return HOLD
        e = self.equity()
        spend = e * BUY_PCT // 100
        waiting_buys = sum(s.pending[2] for s in self.assets.values()
                           if s.pending is not None and s.pending[0] == "buy")
        if spend > self.btc - waiting_buys:
            return HOLD
        st.pending = ("buy", t, spend)
        return {"action": "buy", "pct": BUY_PCT}


def main():
    """Answer every line on stdin with one decision line on stdout, flushed at once,
    until end of input."""
    bot = Bot()
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        out.write(json.dumps(bot.decide(line), separators=(",", ":")) + "\n")
        out.flush()


if __name__ == "__main__":
    main()
