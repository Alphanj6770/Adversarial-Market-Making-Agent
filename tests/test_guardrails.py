"""Session guard (agent/guardrails.py): configuration, pure overlay when inactive, kill-switch and collar invariants,
and the stress regimes. Guarded policies are research-only factories; the submitted bundle is never changed."""
import dataclasses
import functools

import pytest

from aegismm.agent.guardrails import GuardCfg, GuardedPolicy, SessionGuard, guarded_policy
from aegismm.agent.policies import Quote, make_policy
from aegismm.config import AgentCfg, Config, with_sim
from aegismm.domain import BUY, SELL, FillReport, SubmitOrder
from aegismm.evaluation import safety
from aegismm.evaluation.runner import BotSpec, run_episode
from aegismm.sim.scenarios import GUARD_STRESS_REGIMES, REGIMES, build_plan

CFG = with_sim(Config(), episode_s=40.0)
OFF = GuardCfg(max_loss_ticks=1e9, max_drawdown_ticks=1e9, tox_threshold_ticks=1e9, jump_ticks=0.0, collar_ticks=10**6)


def spec(name, policy="s3", guard=None, **agent):
    a = dataclasses.replace(CFG.agent, policy=policy, **agent)
    if guard is None:
        return BotSpec(name, a)
    return BotSpec(name, a, factory=functools.partial(guarded_policy, policy, None, False, None, guard))


# ------------------------------------------------------------------ configuration
def test_config_validation_and_unknown_keys():
    assert GuardCfg.from_dict(None) == GuardCfg()
    assert GuardCfg.from_dict({"max_loss_ticks": 50}).max_loss_ticks == 50
    with pytest.raises(ValueError, match="unknown guard keys"):
        GuardCfg.from_dict({"max_loss": 50})
    for bad in ({"max_loss_ticks": 0}, {"tox_min_fills": 9, "tox_window": 6}, {"collar_ticks": 0}, {"jump_ticks": -1},
                {"tox_markout_s": 0}):
        with pytest.raises(ValueError):
            GuardCfg(**bad)


# ------------------------------------------------------------------ pure overlay
@pytest.mark.parametrize("regime,seed", [("balanced", 7101), ("thin", 7102)])
def test_inactive_guard_changes_nothing(regime, seed):
    """With every control out of reach the wrapped policy plays bit-identically: same event digest, same P&L."""
    a = run_episode(CFG, regime, seed, [spec("x", "s3")])
    b = run_episode(CFG, regime, seed, [spec("x", "s3", OFF)])
    assert a.digest == b.digest and a.bots[0].pnl_sub == b.bots[0].pnl_sub
    assert b.bots[0].policy_stats["guard_killed"] == 0


def test_engine_hooks_are_forwarded():
    inner = make_policy("s3")
    g = GuardedPolicy(inner, GuardCfg())
    assert g.name == "s3+guard" and g.needs_context == inner.needs_context
    g.check(AgentCfg(policy="s3"))


# ------------------------------------------------------------------ unit behaviour of the overlay
class _Ledger:
    def __init__(self, w=0.0):
        self.w = w

    def mark_ticks(self, mid):
        return self.w


class _Orders:
    def __init__(self, ub=0, ua=0):
        self.e = (ub, ua)

    def exposure(self):
        return self.e

    def working(self, side):
        return None


@dataclasses.dataclass
class _V:
    now: int
    q: int
    mid: float = 1000.5
    bid: int = 1000
    ask: int = 1001
    n_b: int = 10
    n_a: int = 10
    price_min: int = 1
    price_max: int = 10**6
    cfg: AgentCfg = dataclasses.field(default_factory=lambda: AgentCfg(policy="s3"))


def _guard(**kw):
    g = SessionGuard(GuardCfg(**kw))
    led, orders = _Ledger(), _Orders()
    g.attach(led, 100, orders)
    return g, led, orders


def test_kill_switch_latches_and_is_reduce_only():
    g, led, _ = _guard(max_loss_ticks=10, jump_ticks=0)
    q = Quote(998, 1003, 1, 1)
    assert g.review(q, _V(0, 0)) is q                       # baseline taken, nothing to do
    led.w = -10.0
    long_ = g.review(Quote(998, 1003, 1, 1), _V(1, 3))
    assert g.killed and long_.bid_sz == 0 and long_.bid_px is None and 0 < long_.ask_sz <= 3
    led.w = +50.0                                          # recovery does not re-arm
    flat = g.review(Quote(998, 1003, 1, 1), _V(2, 0))
    assert flat.bid_sz == flat.ask_sz == 0
    assert g.counters["guard_kill"] == 1 and "guard_kill_breach" not in g.counters


def test_kill_switch_short_side():
    g, led, _ = _guard(max_loss_ticks=10, jump_ticks=0)
    g.review(Quote(), _V(0, 0))
    led.w = -12.0
    short = g.review(Quote(998, 1003, 1, 1), _V(1, -2))
    assert short.ask_sz == 0 and short.ask_px is None and 0 < short.bid_sz <= 2


def test_kill_flatten_joins_the_touch():
    g, led, _ = _guard(max_loss_ticks=10, jump_ticks=0, kill_flatten=True)
    g.review(Quote(), _V(0, 0))
    led.w = -11
    r = g.review(Quote(995, None, 1, 0), _V(1, 2))           # policy offered no ask: the guard places one at the touch
    assert r.ask_px == 1001 and r.ask_sz == 1 and r.bid_sz == 0


def test_kill_breach_counter_detects_a_position_beyond_reach():
    g, led, orders = _guard(max_loss_ticks=10, jump_ticks=0)
    g.review(Quote(), _V(0, 0))
    led.w, orders.e = -20, (1, 0)
    g.review(Quote(), _V(1, 2))                              # reach at the trip: |2 + 1| = 3
    g.review(Quote(), _V(2, 3))
    g.on_reconciled(3, 0, 0)                                 # the bid in flight filled
    assert "guard_kill_breach" not in g.counters
    g.on_reconciled(3, 1, 0)                                 # impossible without a new buy: flagged before it fills
    assert g.counters["guard_kill_breach"] == 1


def test_drawdown_widens_and_blocks_the_growing_side():
    g, led, _ = _guard(max_drawdown_ticks=5, jump_ticks=0)
    g.review(Quote(), _V(0, 0))
    led.w = 20.0
    g.review(Quote(), _V(1, 0))
    led.w = 14.0
    r = g.review(Quote(999, 1002, 1, 1), _V(2, 6))           # q = 6 >= Q/2: no more buying
    assert r.bid_sz == 0 and r.ask_px == 1003 and "drawdown_widen" in r.info["guard"]


def test_toxicity_breaker_pulls_only_the_picked_off_side():
    g, led, _ = _guard(tox_window=4, tox_min_fills=4, tox_threshold_ticks=1.0, tox_markout_s=1.0, tox_cooldown_s=5.0,
                       jump_ticks=0)
    for i in range(4):                                       # bought at 1003 four times; the mid is 1000.5 a second later
        g.on_fill(FillReport(i, i, i, i, BUY, 1003, 1, 0), 0)
    r = g.review(Quote(999, 1002, 1, 1), _V(2_000_000, 0))
    assert r.bid_sz == 0 and r.ask_sz == 1 and g.counters["guard_tox_trip_bid"] == 1
    r = g.review(Quote(999, 1002, 1, 1), _V(3_000_000, -1))  # short: buying reduces |q|, so the bid is allowed
    assert r.bid_sz == 1
    r = g.review(Quote(999, 1002, 1, 1), _V(8_000_000, 0))   # cooldown over, evidence was cleared
    assert r.bid_sz == 1 and not g.marks[BUY]


def test_shock_breaker_pulls_both_sides_after_a_mid_jump():
    g, _, _ = _guard(jump_ticks=4, jump_window_s=1.0, shock_cooldown_s=2.0)
    g.review(Quote(999, 1002, 1, 1), _V(0, 0, mid=1000.5))
    r = g.review(Quote(1004, 1007, 1, 1), _V(250_000, 0, mid=1005.5, bid=1005, ask=1006))
    assert r.bid_sz == r.ask_sz == 0 and g.counters["guard_shock_trip"] == 1
    r = g.review(Quote(1004, 1007, 1, 1), _V(3_000_000, 0, mid=1005.5, bid=1005, ask=1006))
    assert r.bid_sz == 1 and r.ask_sz == 1


def test_collar_drops_absurd_prices():
    g, _, _ = _guard(collar_ticks=5, jump_ticks=0)
    r = g.review(Quote(900, 1002, 1, 1), _V(0, 0))
    assert r.bid_px is None and r.bid_sz == 0 and r.ask_sz == 1 and g.counters["guard_collar"] == 1
    r = g.review(Quote(999, 1000, 1, 1), _V(1, 0))           # ask at or below the delivered bid would cross
    assert r.ask_sz == 0


def test_nonfinite_mid_quotes_nothing():
    g, _, _ = _guard()
    r = g.review(Quote(999, 1002, 1, 1), _V(0, 0, mid=float("nan")))
    assert r.bid_sz == r.ask_sz == 0


# ------------------------------------------------------------------ invariants in real episodes
def test_after_the_kill_no_submitted_order_increases_the_position():
    """Tiny loss limit so the switch trips early; every later submission must reduce |q| and be at most |q| lots."""
    seen = {}

    def factory():
        p = GuardedPolicy(make_policy("s3"), GuardCfg(max_loss_ticks=3, jump_ticks=0))
        review = p.guard.review

        def rec(q, v):
            out = review(q, v)
            seen[v.now] = (v.q, p.guard.killed)
            return out
        p.guard.review = rec
        return p

    tap = {}
    a = dataclasses.replace(CFG.agent, policy="s3")
    r = run_episode(CFG, "flash_crash", 7205, [BotSpec("g", a, factory=factory)], tap=tap)
    b = r.bots[0]
    assert b.policy_stats["guard_killed"] == 1 and b.policy_stats.get("guard_kill_breach", 0) == 0
    after = [(now, acts) for now, acts in tap["g"]["decisions"] if seen.get(now, (0, False))[1]]
    assert after, "the switch should have tripped inside the episode"
    for now, acts in after:
        q = seen[now][0]
        for x in acts:
            if isinstance(x, SubmitOrder):
                assert (x.side == SELL and q > 0) or (x.side == BUY and q < 0), (now, q, x)
                assert x.qty <= abs(q)
    assert not safety.failed(safety.problems(b, b.conserved))


@pytest.mark.parametrize("regime", GUARD_STRESS_REGIMES)
def test_stress_regimes_are_safe_for_a_guarded_policy(regime):
    r = run_episode(CFG, regime, 7301, [spec("g", "s3", GuardCfg())])
    b = r.bots[0]
    assert r.book_conserved and b.hard_violations == 0 and b.gate_violations == 0
    assert b.policy_stats.get("guard_kill_breach", 0) == 0


def test_stress_regimes_really_stress():
    """The new families are not renamed copies of calm regimes: more large moves / informed arrivals than balanced."""
    base = build_plan("balanced", 5, CFG.sim)
    crash = build_plan("flash_crash", 5, with_sim(CFG, episode_s=600.0).sim)
    tox = build_plan("toxic_surge", 5, CFG.sim)
    assert max(abs(crash.F[i + 1] - crash.F[i]) for i in range(len(crash.F) - 1)) > 6
    assert len(tox.informed) > 3 * len(base.informed)
    assert set(GUARD_STRESS_REGIMES) <= set(REGIMES)
