"""Official tournament adapter: intentionally unimplemented.

The supplied brief does not specify the SDK, protocol, market type, fees, limits or scoring.
Implement `VenueAdapter` here on receipt of the organizer's contract and sample messages, then
(1) map each turn/report to the normalized events in `aegismm.domain`, (2) declare `Capabilities`
truthfully so unavailable predictors degrade to inventory-only quoting, (3) reproduce a scored
official example before trusting any score, and (4) record SDK/config/artifact hashes.
See docs/tournament.md for the checklist.
"""
from __future__ import annotations

from .contract import Capabilities


class OfficialAdapter:
    def __init__(self, *args, **kwargs) -> None:
        raise NotImplementedError("official contract not supplied; see docs/tournament.md")

    def capabilities(self) -> Capabilities:  # pragma: no cover
        raise NotImplementedError
