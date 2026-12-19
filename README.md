# trend-vol-target

[![tests](https://github.com/martiayuso/trend-vol-target/actions/workflows/tests.yml/badge.svg)](https://github.com/martiayuso/trend-vol-target/actions/workflows/tests.yml)

A leveraged stock strategy that is **only invested while the market is trending up**, and sizes its
exposure to recent volatility: more leverage when markets are calm, less when they are turbulent, up
to 4x.

This repository contains:
- a backtest on real data in the US (2000–2026) and four other regions (1991–2026), including trading
  costs and the cost of borrowing;
- tests that download the data and reproduce the published numbers;
- a command that turns today's signal into futures contracts for any account size.

![Trend + vol target vs SPY](docs/backtest.png)

## The rule

| | |
|---|---|
| Trend filter | invested only when the S&P 500 total-return index closes above its 200-day average; otherwise all cash |
| Exposure when invested | 30% ÷ recent volatility, capped at 4x |
| Recent volatility | exponentially weighted volatility of daily returns, half-life 20 days, annualised |
| Timing | decided at today's close, traded at the next close; the position is reset to target every day |
| Financing | borrowing at the T-bill rate + 0.40% a year (roughly what futures cost); spare cash earns the T-bill rate |
| Trading costs | 2 bp per unit traded |

**Why it can work.** Two well-documented patterns:
- Most deep market losses happen below the 200-day average, so stepping aside then avoids much of a
  crash.
- Calm markets tend to stay calm, so leverage is cheapest in risk terms exactly when it is applied.

**Why it can fail.**
- In choppy markets the filter whipsaws: it sells after a drop and buys back after the rebound. That is
  what happened in 2022 and again in 2026.
- A sudden crash while fully leveraged (as on 19 October 1987) would hit at up to 4x before the rule
  can react.
- Without trends it has no edge.

## Results on real data

### United States, 2000-01-03 to 2026-11-30

| | Trend + vol target 30% | SPY |
|---|---|---|
| Annual return | **10.35%** | 8.02% |
| Volatility | 26.0% | 19.3% |
| Sharpe ratio | 0.44 | 0.40 |
| Worst loss (peak to trough) | −44.2% | −55.2% |
| Worst calendar year | −28.6% (2022) | −36.8% (2008) |
| Longest time below a previous peak | 3.2 years | 6.6 years |
| 2008 / 2022 / 2026 (to Nov) | −2.4% / −28.6% / −13.6% | −36.8% / −18.2% / +8.3% |
| Edge over SPY | +2.13 points a year (t-statistic 0.58) | |
| Chance of a drawdown worse than −80% within 20 years¹ | 0.5% | 0.4% |
| Time invested / average exposure | 74% of days / 1.81x | 100% / 1x |
| $10,000 grew to | $141,561 | $79,834 |

¹ From a block bootstrap of the strategy's own daily returns.

The edge is positive but **not statistically convincing** (t 0.58), and it came mostly from sidestepping
the 2000–2002 and 2008 crashes. Since then the rule has gone through long stretches behind SPY.

### Four other regions, mid-1991 to 2026-10-30 (US-dollar returns)

| Region | Rule | Market | Rule worst loss | Market worst loss |
|---|---|---|---|---|
| Developed ex-US | **11.17%** | 6.74% | −56.8% | −59.2% |
| Europe | **11.60%** | 8.23% | −59.3% | −62.1% |
| Asia-Pacific ex-Japan | **13.48%** | 8.69% | −64.9% | −62.5% |
| Japan | 2.57% | **3.63%** | −68.8% | −59.8% |

The rule beat the local market in three of the four regions. It lost in Japan, where 35 years of false
starts gave the trend filter little to work with.

### Lower targets and borrowing costs (US, 2000–2026)

| Variant | Annual return | Worst loss |
|---|---|---|
| Target 30%, max 4x (this rule) | 10.35% | −44.2% |
| Target 20%, max 3x | 8.49% | −30.7% |
| Target 15%, max 4x | 7.24% | −22.7% |
| Target 30% with a retail margin loan (T-bill + 1.5%) | 9.06% | |

Lower targets are much safer but give up most of the return. With an expensive margin loan the edge
over SPY is about halved; futures keep the financing cost low.

### How this rule was chosen

This was one of 27 leveraged rules in 8 families, all developed on US data from 1927 to 1999. Over that
period this rule earned 22.1% a year against 10.8% for the market, with a worst loss of −60% against
−84%. The best variant of each family was frozen and run **once** on 2000–2026 and on the four other
regions. **The edge after 1999 was far smaller than in development**: about 2 points a year instead of
11.

The rule was also run through a separate synthetic stress test, which is not part of this repository:
9 simulated market regimes, 1,000 30-year paths each. Its median return beat SPY's in all 9. But it was
classed as **fragile**: the chance of an 80% drawdown over 30 years rose to
- 64% in a world with frequent crashes,
- 22% in a Japan-style "lost decades" world,
- 14% in a world without trends.

The 20% target passed every stress test, at the cost of a lower real return.

## Quick start

```bash
git clone <this repository> && cd trend-vol-target
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

pytest                                                    # unit tests + the real-data tests
trendvol backtest --end 2026-11-30 --years --risk         # the US table above, plus calendar years
trendvol markets --end 2026-11-30                         # the rule in all five markets
trendvol backtest --region europe                         # one region in detail
trendvol backtest --target-vol 0.20 --max-leverage 3      # a safer variant
trendvol backtest --financing-spread 0.015                # with a retail margin loan
```

Data is downloaded on first use and cached in `./data`: SPY from Yahoo Finance, the T-bill rate from
FRED, and the daily T-bill return and regional markets from the Kenneth French data library. No account
or API key is needed.

## The real-data tests

`tests/test_real_data.py` downloads the data and checks:
- **US 2000–2026:** SPY earned 8.02% a year; the rule earned 10.35%, with a worst loss of −44.2% and a
  t-statistic of 0.58.
- **Calendar years:** the rule lost 2.4% in 2008, 28.6% in 2022 and 13.6% in 2026 to November.
- **Variants:** the 20% / 3x version earned 8.49%, the 15% version 7.24%, and the rule with a retail
  margin loan 9.06%.
- **Other regions:** the rule's and the market's returns in developed ex-US, Europe, Japan (where the
  rule loses) and Asia-Pacific ex-Japan.

If a data source can't be reached, the tests are skipped rather than failed. The other tests check the
simulator (financing, costs, drift, total loss), the trend and volatility signals, the one-day trading
delay, contract sizing and the order logic. Both run on every push through GitHub Actions.

## From signal to positions

```bash
cp examples/instruments.toml instruments.local.toml       # fill in today's futures price
trendvol signal --equity 100000 --instruments instruments.local.toml --positions examples/positions.toml
```

The output shows:
- the trend state and recent volatility;
- the target exposure to trade at the next close;
- the number of Micro E-mini S&P 500 contracts, and the exposure actually achieved after rounding;
- with `--positions`, the orders needed.

**Small accounts:** one micro contract is roughly $30,000 of exposure, and the rule runs at up to 4x.
On a small account, rounding to whole contracts changes the exposure noticeably; the output shows by
how much.

## Connecting a broker

This project deliberately contains **no broker connection**. To paper-trade or trade it, implement the
three methods of `trendvol.broker.Broker` for your broker's API:

```python
from trendvol.broker import rebalance

class MyBroker:
    def equity(self) -> float: ...                         # account value
    def positions(self) -> dict[str, int]: ...             # symbol -> contracts
    def submit(self, symbol: str, quantity: int) -> None: ...  # order at the close

rebalance(MyBroker(), {"MES": 8})                          # sends only the difference
```

`DryRunBroker` implements the same interface and only prints the orders.

## Project layout

```
src/trendvol/
  strategy.py   the rule: trend filter, volatility estimate, target exposure, backtest
  engine.py     portfolio simulator (financing, costs, total loss) and metrics
  data.py       downloads and assembly of the public data (US and four regions)
  sizing.py     exposure -> whole futures contracts
  broker.py     broker interface, dry-run broker, order calculation
  report.py     tables and the chart
  cli.py        `trendvol backtest`, `trendvol markets` and `trendvol signal`
tests/          unit tests and the real-data tests
examples/       instrument and position file templates
```

## Limitations

- **Stocks:** the US backtest uses SPY's total return, which includes the ETF's fee. Regional returns
  are market indices in US dollars with no fee.
- **Execution:** trades happen at the closing price with a fixed cost. Futures roll costs and the
  futures basis are not modelled.
- **Turnover:** the position is reset every day, about 21 times the account value a year. Rounding to
  whole contracts naturally skips the smallest trades.
- **Financing:** modelled as a fixed spread over T-bills; in practice it varies with rates and broker.
- **Currency:** returns are in US dollars. An investor in another currency also carries the exchange
  rate on the capital (with futures, only on the margin and profits).

## Disclaimer

This is research code, not investment advice. Leverage can lose more than an unleveraged investment,
quickly. Past and simulated results do not guarantee future returns.

MIT License.
