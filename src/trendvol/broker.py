"""A minimal, broker-agnostic interface.

This project does not connect to any broker. To trade the signal (on paper or for real), write a
class with the three methods of `Broker` for your broker's API and pass it to `rebalance`.
`DryRunBroker` only prints the orders it would send.
"""
from __future__ import annotations

from typing import Protocol


class Broker(Protocol):
    def equity(self) -> float:
        """Account value in the currency used for sizing."""

    def positions(self) -> dict[str, int]:
        """Current futures positions: symbol -> number of contracts (negative = short)."""

    def submit(self, symbol: str, quantity: int) -> None:
        """Send an order for `quantity` contracts (negative = sell), to execute at the close."""


def orders_for(target: dict[str, int], current: dict[str, int]) -> dict[str, int]:
    """Orders that move `current` positions to `target`; symbols missing from target are closed."""
    symbols = sorted(set(target) | set(current))
    orders = {s: target.get(s, 0) - current.get(s, 0) for s in symbols}
    return {s: q for s, q in orders.items() if q != 0}


def rebalance(broker: Broker, target: dict[str, int]) -> dict[str, int]:
    orders = orders_for(target, broker.positions())
    for symbol, quantity in orders.items():
        broker.submit(symbol, quantity)
    return orders


class DryRunBroker:
    """Holds positions in memory and prints orders instead of sending them."""

    def __init__(self, equity: float, positions: dict[str, int] | None = None):
        self._equity = float(equity)
        self._positions = dict(positions or {})
        self.sent: list[tuple[str, int]] = []

    def equity(self) -> float:
        return self._equity

    def positions(self) -> dict[str, int]:
        return dict(self._positions)

    def submit(self, symbol: str, quantity: int) -> None:
        self.sent.append((symbol, quantity))
        self._positions[symbol] = self._positions.get(symbol, 0) + quantity
        print(f"DRY RUN  {'BUY ' if quantity > 0 else 'SELL'} {abs(quantity):>4d} {symbol}  (at the close)")
