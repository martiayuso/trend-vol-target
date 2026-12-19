"""The rule: a trend filter plus volatility targeting on US stocks, with up to 4x leverage.

- At each close, if the stock index (total return) is above its 200-day average, the target exposure
  is 30% divided by recent volatility, capped at 4x. Otherwise the target is 0: all cash.
- Recent volatility: exponentially weighted root mean square of daily returns, half-life 20 days,
  annualised.
- The target decided at close t is traded at close t+1. The position is reset to target every day.
- Costs: 2 bp per unit traded. Borrowed cash pays the T-bill rate + 0.40% a year (roughly the cost
  of the same exposure through futures); spare cash earns the T-bill rate.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .engine import simulate

TARGET_VOL = 0.30
MAX_LEVERAGE = 4.0
SMA_DAYS = 200
HALFLIFE = 20
COST_BP = 2.0
SPREAD = 0.0040


def name(target_vol: float = TARGET_VOL, max_leverage: float = MAX_LEVERAGE) -> str:
    return f"Trend + vol target {100 * target_vol:g}% (max {max_leverage:g}x)"


def ewma_vol(r: pd.Series, halflife: int = HALFLIFE) -> np.ndarray:
    """Annualised volatility from an exponentially weighted mean of squared returns (first 20 days NaN)."""
    a = 1 - np.exp(np.log(0.5) / halflife)
    x = r.fillna(0).to_numpy()
    out = np.full(len(x), np.nan)
    num = den = 0.0
    for t in range(len(x)):
        num = x[t] ** 2 + (1 - a) * num
        den = 1 + (1 - a) * den
        if t >= 19:
            out[t] = np.sqrt(num / den * 252)
    return out


def above_sma(r: pd.Series, n: int = SMA_DAYS) -> np.ndarray:
    """1 where the total-return price is above its n-day average, else 0 (0 for the first n-1 days)."""
    px = np.cumprod(1 + r.fillna(0).to_numpy())
    c = np.r_[0.0, np.cumsum(px)]
    sma = np.full(len(px), np.nan)
    sma[n - 1:] = (c[n:] - c[:-n]) / n
    with np.errstate(invalid="ignore"):
        return np.where(np.isnan(sma), 0.0, (px > sma).astype(float))


def target_exposure(r: pd.Series, target_vol: float = TARGET_VOL, max_leverage: float = MAX_LEVERAGE) -> pd.Series:
    """Exposure decided at each close from returns up to that close."""
    with np.errstate(divide="ignore", invalid="ignore"):
        lev = np.nan_to_num(np.minimum(target_vol / ewma_vol(r), max_leverage))
    return pd.Series(lev * above_sma(r), index=r.index, name="target_exposure")


def backtest(D: pd.DataFrame, target_vol: float = TARGET_VOL, max_leverage: float = MAX_LEVERAGE,
             financing_spread: float | None = None, cost_multiplier: float = 1.0) -> pd.Series:
    """Daily returns of the rule on market data D (columns stocks, rf).

    financing_spread replaces the borrowing spread (for example 0.015 for a retail margin loan);
    cost_multiplier scales trading costs.
    """
    sub = D.dropna(subset=["stocks", "rf"])
    sig = target_exposure(sub["stocks"], target_vol, max_leverage).to_numpy()
    W = np.r_[0.0, sig[:-1]][:, None]                            # traded one close later
    out = simulate(sub[["stocks"]].to_numpy(), W, np.ones(len(sub), bool), sub["rf"].to_numpy(),
                   np.array([cost_multiplier * COST_BP]),
                   np.array([SPREAD if financing_spread is None else financing_spread]))
    return pd.Series(out, index=sub.index, name=name(target_vol, max_leverage))
