"""Text tables and the backtest chart."""
from __future__ import annotations

import pandas as pd

from . import engine

STRATEGY_COLOR = "#2a6fdb"
BENCH_COLOR = "#444444"


def table(streams: dict[str, pd.Series], rf: pd.Series, bench: pd.Series, bench_name: str = "SPY") -> pd.DataFrame:
    rows = {}
    for name, r in streams.items():
        s = engine.summary(r, rf, None if r is bench else bench)
        rows[name] = {
            "annual return": f"{100 * s['cagr']:.2f}%",
            "volatility": f"{100 * s['volatility']:.1f}%",
            "Sharpe": f"{s['sharpe']:.2f}",
            "worst loss": f"{100 * s['max_drawdown']:.1f}%",
            "worst year": f"{100 * s['worst_year']:.1f}%",
            "longest under water": f"{s['longest_drawdown_years']:.1f} y",
            f"vs {bench_name} (t-stat)": "" if r is bench else
            f"{100 * s['excess_vs_benchmark']:+.2f}%/y (t {s['t_vs_benchmark']:.2f})",
        }
    return pd.DataFrame(rows).T


def plot(r: pd.Series, bench: pd.Series, path: str, title: str, bench_name: str = "SPY") -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, (ax, ax2) = plt.subplots(2, 1, figsize=(10, 6.4), sharex=True, gridspec_kw={"height_ratios": [2.2, 1]})
    for s, name, color, lw in ((bench, bench_name, BENCH_COLOR, 1.6), (r, r.name, STRATEGY_COLOR, 2.0)):
        w = 10_000 * (1 + s).cumprod()
        ax.plot(w.index, w, color=color, lw=lw,
                label=f"{name}: {100 * engine.cagr(s):.1f}%/yr, ${w.iloc[-1]:,.0f}")
        ax.annotate(name, (w.index[-1], w.iloc[-1]), xytext=(6, 0), textcoords="offset points",
                    color="#222222", va="center", fontsize=9)
        dd = w / w.cummax() - 1
        ax2.plot(dd.index, 100 * dd, color=color, lw=1.2)
    ax.set_yscale("log")
    ax.set_ylabel("growth of $10,000 (log scale)")
    ax.legend(loc="upper left", frameon=False)
    ax.set_title(title, loc="left", fontsize=11)
    ax2.set_ylabel("drawdown (%)")
    for a in (ax, ax2):
        a.grid(True, color="#e6e6e6", lw=0.8)
        a.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
