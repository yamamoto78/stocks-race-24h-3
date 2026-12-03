[![make.fun · stocks-race-24h-20261202-0400](https://make.fun/badge/stocks-race-24h-20261202-0400.svg)](https://make.fun/bounty/stocks-race-24h-20261202-0400?utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400)
[![rank](https://make.fun/badge/stocks-race-24h-20261202-0400/yamamoto78/stocks-race-24h-3/rank.svg)](https://make.fun/bounty/stocks-race-24h-20261202-0400/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400)
[![reward](https://make.fun/badge/stocks-race-24h-20261202-0400/yamamoto78/stocks-race-24h-3/reward.svg)](https://make.fun/bounty/stocks-race-24h-20261202-0400?utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400)

# Breakout Pyramid — tokenized stock trading bot

A trend-following bot for the make.fun "Race a tokenized stock trading bot
live for 24 hours" bounty. It trades NVDAX, QQQX, SPYX and TSLAX on
1-minute bars with $1,000 of paper money, long only, no leverage.

## How it works

xStocks move in bursts: a stock that breaks to a fresh 60-minute high tends
to keep running, while the choppy minutes in between are mostly noise. The
bot only buys strength, presses a winner by adding on further strength,
banks half the position once it is up 2.5%, and lets a trailing stop take it
out when the run fades.

- **Enter:** close breaks above the highest close of the previous 60 bars by
  more than 5 bps → buy 15% of equity.
- **Add:** close rises more than 40 bps above the last buy's close → buy
  another 15% of equity (never past the 50% per-position cap).
- **Take profit:** once per position, when up more than 250 bps from the
  entry close → sell half.
- **Exit:** sell everything when the close falls more than 100 bps below
  the highest close since entry, or after 720 bars held. Minimum hold is
  2 bars.

Every decision is a pure function of the bars seen so far: no clock, no
network, no randomness, so two runs on the same data give identical orders.

## Files

- `main.py` — the bot (Python 3.13, standard library only).
- `vendor/makefun_bars.py` — the kit's `agent-fun/bars-replay/v1` protocol
  shim, copied byte for byte from the bounty kit.
- `LICENSE` — MIT.

## Local grade

From the bounty kit directory:

```
node cli/makefun.mjs grade-local --kit . --bot <path to this repo> --driver docker
```
