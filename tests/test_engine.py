import numpy as np
import pandas as pd
import pytest

from trendvol import engine


def run(R, W, reb, rf=0.0, cost=0.0, spread=0.0):
    R = np.asarray(R, float)
    T, n = R.shape
    return engine.simulate(R, np.asarray(W, float), np.asarray(reb, bool), np.full(T, rf),
                           np.full(n, cost), np.full(n, spread))


def test_unlevered_daily_rebalance_equals_asset():
    R = np.array([[0.01], [-0.02], [0.03]])
    out = run(R, np.ones((3, 1)), [True] * 3)
    assert out[0] == 0.0                       # weights set at day 0's close earn from day 1
    assert np.allclose(out[1:], R[1:, 0])


def test_cash_earns_rf_and_borrowing_pays_spread():
    R = np.zeros((2, 1))
    half = run(R, [[0.5]] * 2, [True] * 2, rf=0.0001)
    assert np.allclose(half[1], 0.5 * 0.0001)          # half in cash earns rf
    lev = run(R, [[2.0]] * 2, [True] * 2, rf=0.0001, spread=0.0252)
    assert np.allclose(lev[1], -1.0 * (0.0001 + 0.0252 / 252))  # borrowed 1x pays rf + spread


def test_trading_cost_charged_on_change_in_weights():
    R = np.zeros((2, 1))
    out = run(R, [[1.0], [1.0]], [True, True], cost=10.0)
    assert out[0] == pytest.approx(-10 / 1e4)            # buy 1x from cash
    assert out[1] == pytest.approx(0.0)                  # no change, no cost


def test_weights_drift_between_rebalances():
    R = np.array([[0.0, 0.0], [0.10, 0.0], [0.10, 0.0]])
    W = np.tile([0.5, 0.5], (3, 1))
    out = run(R, W, [True, False, False])
    assert out[1] == pytest.approx(0.05)
    assert out[2] == pytest.approx(0.55 / 1.05 * 0.10)  # stock weight drifted up to 0.55/1.05


def test_ruin_stops_the_portfolio():
    R = np.array([[0.0], [-0.40], [0.50]])
    out = run(R, [[3.0]] * 3, [True] * 3)
    assert out[1] == -1.0 and out[2] == 0.0


def test_metrics_on_known_series():
    idx = pd.bdate_range("2020-01-01", periods=3)
    r = pd.Series([0.10, -0.50, 0.20], index=idx)
    assert engine.max_drawdown(r) == pytest.approx(-0.5)
    s = pd.Series(0.0004, index=pd.bdate_range("2000-01-03", "2009-12-31"))
    assert engine.cagr(s) == pytest.approx((1.0004 ** len(s)) ** (1 / engine.years(s)) - 1)


def test_newey_west_equals_plain_t_without_lags():
    x = np.random.default_rng(0).normal(0.1, 1.0, 500)
    plain = x.mean() / (x.std(ddof=0) / np.sqrt(len(x)))
    assert engine.newey_west_t(x, lags=0) == pytest.approx(plain)


def test_month_end_mask():
    idx = pd.to_datetime(["2024-01-30", "2024-01-31", "2024-02-01", "2024-02-29", "2024-03-01"])
    assert engine.month_end_mask(idx).tolist() == [False, True, False, True, True]
