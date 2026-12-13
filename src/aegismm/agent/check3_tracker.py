"""Research version of the competition tracker with the CHECK 3 repair (docs/CHECK3_PLAN.md section 5, finding C27). Nothing deployed uses
it: S6 and S7 bundles were fitted on the features of `competition.CompetitionTracker`, and changing those silently would change them.

The repair: a new queue record starts with no unexplained trade, and with `known` telling whether its price is inside the delivered
depth. The original passes the visibility as the trade count, so a visible order starts one traded lot ahead and an invisible one
starts as known."""
from __future__ import annotations

from .competition import CompetitionTracker, _Queue


class CompetitionTrackerV2(CompetitionTracker):
    def _track(self, orders) -> None:
        for o in orders.active():
            if o.cid not in self.queue:
                size = self.levels[o.side].get(o.price, 0)
                self.queue[o.cid] = _Queue(o.cid, o.side, o.price, ahead=float(size), shown=size, ours=0, traded=0, known=self._visible(o.side, o.price))
