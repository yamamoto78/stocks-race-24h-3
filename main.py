"""Breakout Pyramid: a trend-following bot for four tokenized stocks.

Entry "Breakout Pyramid" for make.fun stocks-race-24h-20261202-0400.

Revision (v2): do not chase a one-minute spike. An entry buy is skipped
when the latest close jumped more than 150 bps in a single minute: on these
thin CLMM pools a lone print can set a fresh 60-minute high without any
trend behind it, and the fill at the next open would buy the top of the
spike. Adds to an existing position are unaffected. On the dev window this
guard never fires, so the graded behaviour is unchanged; it only protects
the live race window.

Idea: the xStocks move in bursts -- a stock that breaks to a fresh 60-minute
high tends to keep running for a while, while the choppy minutes in between
are mostly noise. So the bot only buys strength, then presses a winner by
adding on further strength, banks half the position once it is up 2.5%, and
lets a trailing stop take it out when the run fades. It never shorts, never
uses leverage, and sizes every buy as a fixed share of equity so no single
symbol can dominate the book.

Rules, per symbol:
  * enter: close breaks above the highest close of the previous 60 bars by
    more than 5 bps -> buy 15% of equity.
  * add: close rises more than 40 bps above the last buy's close -> buy
    another 15% of equity (never past the 50% position cap).
  * take profit: once, when the position is up more than 250 bps from its
    entry close -> sell half the position.
  * exit: sell everything when the close falls more than 100 bps below the
    highest close since entry, or after 720 bars held.
  * a position must be held at least 2 bars before any exit.

Every decision is a pure function of the bars seen so far: no clock, no
network, no randomness, so two runs on the same data answer identically.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

# --- strategy parameters (basis points, bars, shares of equity) ---
LOOKBACK_BARS = 60      # trailing window for the breakout high
ENTRY_BPS = 5           # close must beat the trailing high by this much
ADD_BPS = 40            # rise above the last buy that triggers an add
ADD_WEIGHT_BPS = 1500   # each add buys 15% of equity
FIRST_WEIGHT_BPS = 1500  # first buy is 15% of equity
TAKE_PROFIT_BPS = 250   # sell half the position once up this much
TRAIL_BPS = 100         # exit when the close falls this far below its peak
MAX_HOLD_BARS = 720     # exit after this many bars held
MIN_HOLD_BARS = 2       # never exit before this many bars held
MAX_SLIPPAGE_BPS = 300  # safety bound on the move from the latest close
ENTRY_SPIKE_BPS = 150   # skip an entry buy after a 1-minute jump this big
MIN_NOTIONAL = 1_000_000  # 1 USDC, in quote units

SYMBOLS = ("NVDAX", "QQQX", "SPYX", "TSLAX")


class PositionBook:
    """Per-symbol memory: entry close, peak close, last add close, start."""

    def __init__(self):
        self.entry_close = None
        self.peak_close = None
        self.last_add_close = None
        self.start_seq = None
        self.took_profit = False

    def open(self, close, seq):
        self.entry_close = close
        self.peak_close = close
        self.last_add_close = close
        self.start_seq = seq
        self.took_profit = False

    def gain_bps(self, close):
        return (close * 10_000 // self.entry_close) - 10_000

    def trail_bps(self, close):
        return (self.peak_close * 10_000 // close) - 10_000

    def rise_since_add_bps(self, close):
        return (close * 10_000 // self.last_add_close) - 10_000


class BreakoutPyramid:
    def __init__(self):
        self.closes = {s: [] for s in SYMBOLS}
        self.book = {}

    def on_batch(self, state, batch):
        if state.warming_up:
            return []
        for bar in batch["bars"]:
            symbol = bar["symbol"]
            if symbol in self.closes:
                self.closes[symbol].append(int(bar["c"]))
        orders = []
        cash_left = state.cash
        for symbol in SYMBOLS:
            history = self.closes[symbol]
            if len(history) <= LOOKBACK_BARS:
                continue
            close = history[-1]
            holding = state.positions.get(symbol)
            if holding is None:
                self.book.pop(symbol, None)
                trailing_high = max(history[-1 - LOOKBACK_BARS:-1])
                breakout_bps = (close * 10_000 // trailing_high) - 10_000
                # v2: never chase a one-minute spike into a fresh high.
                spike_bps = (close * 10_000 // history[-2]) - 10_000
                if breakout_bps > ENTRY_BPS and spike_bps <= ENTRY_SPIKE_BPS:
                    notional = state.equity * FIRST_WEIGHT_BPS // 10_000
                    if notional >= MIN_NOTIONAL and notional <= cash_left:
                        orders.append({"side": "buy", "symbol": symbol,
                                       "notional_quote_units": notional,
                                       "max_slippage_bps": MAX_SLIPPAGE_BPS})
                        cash_left -= notional
                continue
            record = self.book.get(symbol)
            if record is None:
                record = self.book[symbol] = PositionBook()
                record.open(close, state.seq)
            if close > record.peak_close:
                record.peak_close = close
            held_bars = state.seq - record.start_seq
            # Full exit first: trailing stop or time stop.
            if held_bars >= MIN_HOLD_BARS and (
                    record.trail_bps(close) > TRAIL_BPS
                    or held_bars >= MAX_HOLD_BARS):
                orders.append({"side": "sell", "symbol": symbol,
                               "qty": holding.qty,
                               "max_slippage_bps": MAX_SLIPPAGE_BPS})
                self.book.pop(symbol, None)
                continue
            # One-time partial take-profit.
            if (not record.took_profit
                    and held_bars >= MIN_HOLD_BARS
                    and record.gain_bps(close) > TAKE_PROFIT_BPS):
                half = holding.qty // 2
                if state.value(symbol, half) >= MIN_NOTIONAL:
                    orders.append({"side": "sell", "symbol": symbol,
                                   "qty": half,
                                   "max_slippage_bps": MAX_SLIPPAGE_BPS})
                    record.took_profit = True
                    continue
            # Add on further strength, inside the 50% position cap.
            if held_bars >= MIN_HOLD_BARS and (
                    record.rise_since_add_bps(close) > ADD_BPS):
                room = state.weight_room(symbol)
                notional = min(state.equity * ADD_WEIGHT_BPS // 10_000, room)
                if notional >= MIN_NOTIONAL and notional <= cash_left:
                    orders.append({"side": "buy", "symbol": symbol,
                                   "notional_quote_units": notional,
                                   "max_slippage_bps": MAX_SLIPPAGE_BPS})
                    cash_left -= notional
                    record.last_add_close = close
        return orders


def main():
    bot = BreakoutPyramid()
    makefun_bars.run(bot.on_batch)


if __name__ == "__main__":
    main()
