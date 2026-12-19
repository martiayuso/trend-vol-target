"""Real-data tests, with data downloaded from Yahoo Finance (SPY), FRED (T-bill) and the Kenneth French
data library (daily T-bill return and regional markets).

US: 2000-01-03 to 2026-11-30. Other regions: mid-1991 (after a one-year signal warm-up) to 2026-10-30.
The expected values are the results of the original study, reproduced to within rounding of the data
vendors' adjusted prices."""
import pytest

from trendvol import data, engine, strategy

US = ("2000-01-01", "2026-11-30")
REGION_END = "2026-10-30"
WARMUP = 252


def _load(fn, *args):
    try:
        return fn(*args)
    except Exception as e:  # network or vendor problem: skip rather than fail
        pytest.skip(f"market data unavailable: {e}")


@pytest.fixture(scope="module")
def us():
    return _load(data.us_market)


@pytest.mark.network
def test_us_reproduces_study(us):
    r = strategy.backtest(us).loc[US[0]:US[1]]
    spy = us["stocks"].loc[US[0]:US[1]]
    assert engine.cagr(spy) == pytest.approx(0.0802, abs=0.0005)
    assert engine.cagr(r) == pytest.approx(0.1035, abs=0.0005)
    assert engine.max_drawdown(r) == pytest.approx(-0.442, abs=0.005)
    excess, t = engine.excess_vs_benchmark(r, spy)
    assert t == pytest.approx(0.58, abs=0.05)                  # positive, but not statistically convincing


@pytest.mark.network
def test_us_calendar_years(us):
    years = engine.calendar_years(strategy.backtest(us).loc[US[0]:US[1]])
    assert years[2008] == pytest.approx(-0.024, abs=0.005)     # mostly in cash during the crash
    assert years[2022] == pytest.approx(-0.286, abs=0.005)     # whipsawed in a choppy bear market
    assert years[2026] == pytest.approx(-0.136, abs=0.005)     # to 30 November


@pytest.mark.network
def test_us_variants_and_costs(us):
    def cagr(**kw):
        return engine.cagr(strategy.backtest(us, **kw).loc[US[0]:US[1]])
    assert cagr(target_vol=0.20, max_leverage=3.0) == pytest.approx(0.0849, abs=0.0005)
    assert cagr(target_vol=0.15) == pytest.approx(0.0724, abs=0.0005)
    assert cagr(financing_spread=0.015) == pytest.approx(0.0906, abs=0.0005)


@pytest.mark.network
@pytest.mark.parametrize("region, rule, market", [
    ("dev_ex_us", 0.1117, 0.0674),
    ("europe", 0.1160, 0.0823),
    ("japan", 0.0257, 0.0363),                                 # the rule loses in Japan
    ("asia_pac_ex_japan", 0.1348, 0.0869),
])
def test_other_regions(region, rule, market):
    D = _load(data.regional_market, region)
    start = D.index[WARMUP]
    r = strategy.backtest(D).loc[start:REGION_END]
    assert engine.cagr(D["stocks"].loc[start:REGION_END]) == pytest.approx(market, abs=0.0005)
    assert engine.cagr(r) == pytest.approx(rule, abs=0.0005)
