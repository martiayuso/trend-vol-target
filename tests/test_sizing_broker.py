import pytest

from trendvol.broker import DryRunBroker, orders_for, rebalance
from trendvol.sizing import Instrument, load_instrument, size_position


def test_size_position():
    row = size_position(2.5, 100_000, Instrument("MES", 5.0, 6000.0))
    assert row["contracts_exact"] == pytest.approx(250_000 / 30_000)
    assert row["contracts"] == 8
    assert row["achieved_exposure"] == pytest.approx(8 * 30_000 / 100_000)


def test_unfilled_price_is_rejected(tmp_path):
    f = tmp_path / "i.toml"
    f.write_text('[instrument]\nsymbol="MES"\nmultiplier=5.0\nprice=0.0\n')
    with pytest.raises(ValueError, match="fill in"):
        load_instrument(f)


def test_orders_and_dry_run():
    assert orders_for({"MES": 4}, {"MES": 6}) == {"MES": -2}
    b = DryRunBroker(100_000, {"MES": 6})
    rebalance(b, {"MES": 0})
    assert b.positions() == {"MES": 0}
