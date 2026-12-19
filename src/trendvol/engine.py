"""Portfolio simulator and performance metrics."""
from __future__ import annotations

import numpy as np
import pandas as pd


def simulate(R: np.ndarray, W: np.ndarray, rebalance: np.ndarray, rf: np.ndarray, cost_bp: np.ndarray,
             spread: np.ndarray) -> np.ndarray:
    """Daily total returns of a leveraged portfolio.

    R, W: (T, n) asset returns and target weights. On days where rebalance[t] is True, the portfolio
    is reset to W[t] at the close, paying cost_bp (basis points per unit traded) on the change from
    the drifted weights; on other days the weights drift with returns. Cash earns rf[t]; borrowed cash
    (gross exposure above 1) pays rf[t] plus the exposure-weighted annual spread. If the portfolio
    loses everything, the return is -100% and stays 0 afterwards.
    """
    T, n = R.shape
    out = np.zeros(T)
    h = np.zeros(n)
    for t in range(T):
        gross = h.sum()
        cash = 1.0 - gross
        if cash >= 0:
            fin = cash * rf[t]
        else:
            fin = cash * (rf[t] + (h @ spread) / gross / 252)
        pre = h @ R[t] + fin
        if 1 + pre <= 0:
            out[t] = -1.0
            return out
        drift = h * (1 + R[t]) / (1 + pre)
        if rebalance[t]:
            w = W[t]
            out[t] = (1 + pre) * (1 - np.abs(w - drift) @ cost_bp / 1e4) - 1
            h = w.copy()
        else:
            out[t] = pre
            h = drift
    return out


def month_end_mask(index: pd.DatetimeIndex) -> np.ndarray:
    """True on the last trading day of each month in the index (and on its final day)."""
    m = index.to_period("M")
    return np.r_[m[1:] != m[:-1], True]


# ------------------------------------------------------------------------------------ metrics
def years(r: pd.Series) -> float:
    return (r.index[-1] - r.index[0]).days / 365.25 + 1 / 252


def periods_per_year(r: pd.Series) -> float:
    return len(r) / years(r)


def cagr(r: pd.Series) -> float:
    g = float(np.prod(1 + r.to_numpy()))
    return g ** (1 / years(r)) - 1 if g > 0 else -1.0


def volatility(r: pd.Series) -> float:
    return float(r.std() * np.sqrt(periods_per_year(r)))


def sharpe(r: pd.Series, rf: pd.Series) -> float:
    x = (r - rf.reindex(r.index).fillna(0)).to_numpy()
    return float(x.mean() / x.std(ddof=1) * np.sqrt(periods_per_year(r)))


def max_drawdown(r: pd.Series) -> float:
    w = np.cumprod(1 + r.to_numpy())
    return float(np.min(w / np.maximum.accumulate(w)) - 1)


def longest_drawdown_years(r: pd.Series) -> float:
    """Longest time spent below a previous peak, in years."""
    w = np.cumprod(1 + r.to_numpy())
    under = w < np.maximum.accumulate(w) * (1 - 1e-12)
    best = cur = 0
    for x in under:
        cur = cur + 1 if x else 0
        best = max(best, cur)
    return best / periods_per_year(r)


def calendar_years(r: pd.Series) -> pd.Series:
    return (1 + r).groupby(r.index.year).prod() - 1


def newey_west_t(x, lags: int) -> float:
    """t-statistic of the mean with a Newey-West (Bartlett) standard error."""
    x = np.asarray(x, float)
    d = x - x.mean()
    n = len(d)
    s = d @ d / n
    for lag in range(1, lags + 1):
        s += 2 * (1 - lag / (lags + 1)) * (d[lag:] @ d[:-lag] / n)
    return float(x.mean() / np.sqrt(s / n))


def excess_vs_benchmark(r: pd.Series, bench: pd.Series) -> tuple[float, float]:
    """Annual mean of the monthly log-return difference vs a benchmark, and its t-statistic."""
    a = np.log1p(r).groupby(r.index.to_period("M")).sum()
    b = np.log1p(bench.reindex(r.index).fillna(0)).groupby(r.index.to_period("M")).sum()
    d = (a - b).to_numpy()
    return float(d.mean() * 12), newey_west_t(d, lags=3)


def bootstrap_drawdown_risk(r: pd.Series, horizon_years: int = 20, paths: int = 2000, block: int = 250,
                            seed: int = 20261218) -> dict:
    """Stationary block bootstrap of the daily returns: chance of a drawdown worse than -50% and -80%,
    and of losing everything, within the horizon."""
    x = r.to_numpy()
    rng = np.random.default_rng(seed)
    size = int(round(horizon_years * periods_per_year(r)))
    n50 = n80 = ruin = 0
    for _ in range(paths):
        jumps = rng.random(size) < 1.0 / block
        jumps[0] = True
        starts = rng.integers(len(x), size=size)
        ar = np.arange(size)
        last = np.maximum.accumulate(np.where(jumps, ar, 0))
        y = x[(starts[last] + (ar - last)) % len(x)]
        ruined = bool(np.any(y <= -1))
        w = np.cumprod(1 + np.maximum(y, -1))
        dd = -1.0 if ruined else np.min(w / np.maximum.accumulate(w)) - 1
        n50 += dd < -0.5
        n80 += dd < -0.8
        ruin += ruined
    return {"p_dd50": n50 / paths, "p_dd80": n80 / paths, "p_ruin": ruin / paths}


def summary(r: pd.Series, rf: pd.Series, bench: pd.Series | None = None) -> dict:
    out = {"start": r.index[0].date().isoformat(), "end": r.index[-1].date().isoformat(),
           "cagr": cagr(r), "volatility": volatility(r), "sharpe": sharpe(r, rf),
           "max_drawdown": max_drawdown(r), "longest_drawdown_years": longest_drawdown_years(r),
           "worst_year": float(calendar_years(r).min())}
    if bench is not None:
        out["excess_vs_benchmark"], out["t_vs_benchmark"] = excess_vs_benchmark(r, bench)
    return out
