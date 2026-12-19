import numpy as np
import pandas as pd
import pytest

from trendvol import strategy


def series(values, start="2010-01-01"):
    return pd.Series(values, index=pd.bdate_range(start, periods=len(values)))


def test_ewma_vol_of_constant_returns():
    v = strategy.ewma_vol(series([0.01] * 60))
    assert np.isnan(v[:19]).all()
    assert v[30] == pytest.approx(0.01 * np.sqrt(252))


def test_ewma_vol_matches_pandas():
    r = series(np.random.default_rng(3).normal(0, 0.01, 300))
    ref = np.sqrt((r ** 2).ewm(halflife=20, adjust=True, min_periods=20).mean() * 252).to_numpy()
    assert np.allclose(strategy.ewma_vol(r)[19:], ref[19:])


def test_above_sma():
    up = strategy.above_sma(series([0.001] * 250))
    assert up[:199].sum() == 0 and up[199:].all()
    down = strategy.above_sma(series([-0.001] * 250))
    assert down.sum() == 0


def test_exposure_is_vol_scaled_and_capped():
    r = series([0.001] * 260)                     # steady rise: above the average, very low volatility
    e = strategy.target_exposure(r)
    assert e.iloc[-1] == pytest.approx(strategy.MAX_LEVERAGE)
    noisy = series(np.r_[[0.001] * 220, np.tile([0.03, -0.025], 20)])
    vol = strategy.ewma_vol(noisy)[-1]
    exp = strategy.target_exposure(noisy).iloc[-1]
    assert exp in (0.0, pytest.approx(min(0.30 / vol, 4.0)))


def test_out_of_market_below_average_earns_cash():
    r = series([-0.002] * 260)
    D = pd.DataFrame({"stocks": r, "rf": 0.0001})
    out = strategy.backtest(D)
    assert np.allclose(out.iloc[1:], 0.0001)       # never invested: earns the T-bill rate


def test_trades_one_close_after_signal():
    """A target decided at close t is traded at close t+1, so it earns the return of day t+2."""
    rng = np.random.default_rng(5)
    r = series(np.r_[[0.001] * 220, rng.normal(0.0005, 0.012, 200)])
    D = pd.DataFrame({"stocks": r, "rf": 0.0})
    out = strategy.backtest(D, financing_spread=0.0, cost_multiplier=0.0)
    expected = (strategy.target_exposure(r).shift(2) * r).fillna(0.0)
    assert np.allclose(out, expected)
