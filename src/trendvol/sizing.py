"""Turn a target exposure into whole futures contracts.

The instrument is described in a TOML file (see examples/instruments.toml). Prices change every day
and contract details depend on the broker, so the file must be filled in with current values.
"""
from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Instrument:
    symbol: str
    multiplier: float   # currency per point of price
    price: float        # current price in points

    @property
    def notional(self) -> float:
        return self.price * self.multiplier


def load_instrument(path: str | Path) -> Instrument:
    """Read the stock index futures contract from TOML. Its price must be filled in."""
    with open(path, "rb") as f:
        ins = Instrument(**tomllib.load(f)["instrument"])
    if ins.price <= 0:
        raise ValueError(f"{path}: fill in the current price of {ins.symbol}")
    return ins


def size_position(exposure: float, equity: float, ins: Instrument) -> dict:
    """Contracts for a target exposure (multiple of equity), and the exposure after rounding."""
    exact = exposure * equity / ins.notional
    n = int(round(exact))
    return {"symbol": ins.symbol, "target_exposure": exposure, "target_notional": exposure * equity,
            "contracts_exact": exact, "contracts": n, "achieved_exposure": n * ins.notional / equity}
