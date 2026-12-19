"""Command line: `trendvol backtest`, `trendvol markets` and `trendvol signal`."""
from __future__ import annotations

import argparse
import tomllib

import numpy as np
import pandas as pd

from . import data, engine, report, strategy
from .broker import DryRunBroker, rebalance
from .sizing import load_instrument, size_position

WARMUP = 252          # regional data starts in 1990: the first year only warms up the signals
REGION_NAMES = {"us": "US (SPY)", "dev_ex_us": "Developed ex-US", "europe": "Europe", "japan": "Japan",
                "asia_pac_ex_japan": "Asia-Pacific ex-Japan"}


def _market(region: str, refresh: bool = False) -> pd.DataFrame:
    age = 0 if refresh else None
    return data.us_market(age) if region == "us" else data.regional_market(region, age)


def _default_start(region: str, D: pd.DataFrame) -> pd.Timestamp:
    return pd.Timestamp("2000-01-01") if region == "us" else D.index[WARMUP]


def _rule_args(a: argparse.Namespace) -> dict:
    return dict(target_vol=a.target_vol, max_leverage=a.max_leverage, financing_spread=a.financing_spread,
                cost_multiplier=a.cost_multiplier)


def cmd_backtest(a: argparse.Namespace) -> None:
    D = _market(a.region, a.refresh)
    r = strategy.backtest(D, **_rule_args(a)).loc[a.start or _default_start(a.region, D):a.end]
    mkt, rf = D["stocks"].loc[r.index], D["rf"].loc[r.index]
    bench = "SPY" if a.region == "us" else "market"
    print(f"\n{r.name} vs {REGION_NAMES[a.region]}, {r.index[0].date()} to {r.index[-1].date()}")
    if a.financing_spread is not None or a.cost_multiplier != 1.0:
        print(f"(financing spread {a.financing_spread}, trading costs x{a.cost_multiplier})")
    print(report.table({r.name: r, bench: mkt}, rf, mkt, bench).to_string())
    exp = strategy.target_exposure(D["stocks"].dropna(), a.target_vol, a.max_leverage).loc[r.index]
    print(f"\ninvested {100 * (exp > 0).mean():.0f}% of days, average exposure {exp.mean():.2f}x, "
          f"at the {a.max_leverage:g}x cap {100 * (exp >= a.max_leverage - 1e-9).mean():.0f}% of days")
    if a.years:
        yrs = pd.DataFrame({r.name: engine.calendar_years(r), bench: engine.calendar_years(mkt)})
        print("\nCalendar-year returns (%)\n" + (100 * yrs).round(1).to_string())
    if a.risk:
        for name, s in ((r.name, r), (bench, mkt)):
            p = engine.bootstrap_drawdown_risk(s)
            print(f"\n{name}: chance within 20 years (block bootstrap of daily returns): "
                  f"drawdown worse than -50% {100 * p['p_dd50']:.1f}%, worse than -80% {100 * p['p_dd80']:.1f}%, "
                  f"total loss {100 * p['p_ruin']:.1f}%")
    if a.plot:
        short = r.rename(f"Trend + vol {100 * a.target_vol:g}%")
        report.plot(short, mkt, a.plot, f"{r.name} vs {REGION_NAMES[a.region]}, {r.index[0].year}-"
                    f"{r.index[-1].year} (real data, after costs and financing)", bench)
        print(f"\nchart written to {a.plot}")


def cmd_markets(a: argparse.Namespace) -> None:
    rows = {}
    for region in REGION_NAMES:
        D = _market(region, a.refresh)
        r = strategy.backtest(D, **_rule_args(a)).loc[_default_start(region, D):a.end]
        mkt = D["stocks"].loc[r.index]
        ex, t = engine.excess_vs_benchmark(r, mkt)
        rows[REGION_NAMES[region]] = {
            "period": f"{r.index[0].date()} to {r.index[-1].date()}",
            "rule": f"{100 * engine.cagr(r):.2f}%", "market": f"{100 * engine.cagr(mkt):.2f}%",
            "edge (t-stat)": f"{100 * ex:+.2f}%/y ({t:.2f})",
            "rule worst loss": f"{100 * engine.max_drawdown(r):.1f}%",
            "market worst loss": f"{100 * engine.max_drawdown(mkt):.1f}%"}
    print(f"\n{strategy.name(a.target_vol, a.max_leverage)}: annual return in five markets "
          "(US: SPY; others: US-dollar market returns from the Kenneth French data library)")
    print(pd.DataFrame(rows).T.to_string())


def cmd_signal(a: argparse.Namespace) -> None:
    ins = load_instrument(a.instruments)
    D = data.us_market(max_age_hours=12)
    r = D["stocks"]
    exp = strategy.target_exposure(r, a.target_vol, a.max_leverage)
    vol = strategy.ewma_vol(r)[-1]
    on = bool(strategy.above_sma(r)[-1])
    px = np.cumprod(1 + r.to_numpy())
    last = r.index[-1].date()
    print(f"\n{strategy.name(a.target_vol, a.max_leverage)}, using SPY closes up to {last}")
    print(f"  trend: price {'ABOVE' if on else 'below'} its 200-day average "
          f"({100 * (px[-1] / px[-200:].mean() - 1):+.1f}%)")
    print(f"  recent volatility: {100 * vol:.1f}% a year")
    print(f"  target exposure: {exp.iloc[-1]:.2f}x  (to be traded at the next close)")
    row = size_position(float(exp.iloc[-1]), a.equity, ins)
    print("\n" + pd.DataFrame([row]).set_index("symbol").round(3).to_string())
    if a.positions:
        with open(a.positions, "rb") as f:
            current = {k: int(v) for k, v in tomllib.load(f).get("positions", {}).items()}
        print("\nOrders to reach the target:")
        if not rebalance(DryRunBroker(a.equity, current), {row["symbol"]: row["contracts"]}):
            print("none")


def _rule_options(p: argparse.ArgumentParser) -> None:
    p.add_argument("--target-vol", type=float, default=strategy.TARGET_VOL, help="default 0.30")
    p.add_argument("--max-leverage", type=float, default=strategy.MAX_LEVERAGE, help="default 4")
    p.add_argument("--financing-spread", type=float, default=None,
                   help="annual borrowing spread over T-bills, e.g. 0.015 for a margin loan")
    p.add_argument("--cost-multiplier", type=float, default=1.0)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="trendvol", description="Trend filter + volatility targeting on stocks")
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("backtest", help="run the rule on real data and compare with the market")
    b.add_argument("--region", default="us", choices=list(REGION_NAMES))
    b.add_argument("--start", default=None, help="default 2000-01-01 for the US, mid-1991 for regions")
    b.add_argument("--end", default=None)
    _rule_options(b)
    b.add_argument("--years", action="store_true", help="print calendar-year returns")
    b.add_argument("--risk", action="store_true", help="bootstrap the chance of deep drawdowns")
    b.add_argument("--plot", default=None, help="write a chart to this PNG file")
    b.add_argument("--refresh", action="store_true", help="download fresh data")
    b.set_defaults(func=cmd_backtest)
    m = sub.add_parser("markets", help="the rule vs the market in the US and four other regions")
    m.add_argument("--end", default=None)
    _rule_options(m)
    m.add_argument("--refresh", action="store_true")
    m.set_defaults(func=cmd_markets)
    s = sub.add_parser("signal", help="today's target exposure in futures contracts")
    s.add_argument("--equity", type=float, required=True, help="account value in the instrument's currency")
    s.add_argument("--instruments", required=True, help="TOML file with the current futures price")
    s.add_argument("--positions", default=None, help="TOML file with current positions, to list orders")
    s.add_argument("--target-vol", type=float, default=strategy.TARGET_VOL)
    s.add_argument("--max-leverage", type=float, default=strategy.MAX_LEVERAGE)
    s.set_defaults(func=cmd_signal)
    a = p.parse_args(argv)
    try:
        a.func(a)
    except ValueError as e:
        raise SystemExit(f"error: {e}")


if __name__ == "__main__":
    main()
