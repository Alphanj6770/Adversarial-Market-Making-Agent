"""Venue adapter contract: declared capabilities plus normalized events in, actions out.

The agent core never imports a venue. Each venue (local exchange, tournament mock, the official
SDK once its contract is known) implements `VenueAdapter` and feeds the same engine reducer.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from ..domain import Action


@dataclass(frozen=True)
class Capabilities:
    market_type: str = "clob"            # "clob" | "rfq" | "discrete_game" (only clob is implemented)
    depth_levels: int = 3                # 0 = top of book only, -1 = none
    public_trades: bool = True
    private_fills: bool = True
    supports_cancel: bool = True
    post_only: bool = True
    snapshots: bool = True
    tick_value: float = 0.01
    max_position: int = 10
    msgs_per_s: float = 40.0
    mode: str = "stream"                 # "stream" (async reports) | "batch" (synchronous turns)

    def predictors_available(self) -> dict[str, bool]:
        """Which optional features may be enabled. Missing inputs degrade to inventory-only quoting."""
        return {"wmid": self.depth_levels >= 1, "trade_imbalance": self.public_trades,
                "ofi": self.depth_levels >= 1, "fill_conditioned": self.private_fills}


class VenueAdapter(Protocol):
    def capabilities(self) -> Capabilities: ...

    def send(self, actions: list[Action], now: int) -> None: ...
