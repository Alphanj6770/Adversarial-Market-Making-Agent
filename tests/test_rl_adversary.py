"""The adversary is causal, bounded and honest; randomization is opt-in."""
import pytest

from aegismm.evaluation.runner import run_episode
from aegismm.rl.domain_randomization import STRESS_BOUNDS, TRAIN_BOUNDS, sample
from aegismm.sim.adversary import ACTIONS, Controller, RandomController, make_controller
from aegismm.sim.scenarios import REGIMES, Perturbation, build_plan
from rl_helpers import CFG, SEED, child_bot

S4 = child_bot("s4_joint")


class Script(Controller):
    def __init__(self, seq, **kw):
        super().__init__(0, **kw)
        self.seq = list(seq)

    def choose(self, obs, mask):
        assert len(obs) == 12 and all(abs(x) <= 5 for x in obs)
        a = self.seq.pop(0) if self.seq else 0
        return a if mask[a] else 0


def test_neutral_controls_are_bit_identical():
    for reg in ("balanced", "burst", "shift"):
        ref = run_episode(CFG, reg, SEED, [S4]).digest
        assert run_episode(CFG, reg, SEED, [S4], adversary=make_controller(("neutral",), 1)).digest == ref
        assert run_episode(CFG, reg, SEED, [S4], perturb=Perturbation()).digest == ref


@pytest.mark.parametrize("a", range(1, len(ACTIONS)))
def test_every_action_changes_only_the_future(a):
    def trace(seq):
        tap = {}
        run_episode(CFG, "noisy_informed", SEED, [S4], tap=tap, adversary=Script(seq))
        return tap["x"]["events"]
    base, mod = trace([0] * 9), trace([0, 0, 0, a, a])
    t = 15_000_000
    assert [e for e in base if e[0] < t] == [e for e in mod if e[0] < t]
    if a != 2:                                  # extra informed arrivals need not find an edge in this short episode
        assert base != mod


def test_budget_and_run_length_are_hard():
    c = Script([1] * 9, budget=3, max_run=2)
    run_episode(CFG, "balanced", SEED, [S4], adversary=c)
    assert c.history == [1, 1, 0, 1, 0, 0, 0, 0, 0] and c.budget == 0

    class Cheat(Controller):
        def choose(self, obs, mask):
            return 1
    with pytest.raises(ValueError):
        run_episode(CFG, "balanced", SEED, [S4], adversary=Cheat(0))
    r = RandomController(3)
    run_episode(CFG, "balanced", SEED, [S4], adversary=r)
    assert r.budget >= 0 and any(r.history)


def test_fundamental_is_unreadable_beyond_the_current_block():
    c = Controller(0)
    plan = c.wrap(build_plan("balanced", SEED, CFG.sim))
    with pytest.raises(IndexError):
        plan.f_at(5_000_000)


def test_no_alpha_control_never_gets_informed_flow():
    from aegismm.evaluation.runner import EpisodeSession
    from aegismm.sim.participants import INFORMED_OWNER
    s = EpisodeSession(CFG, "no_alpha", SEED, [S4], adversary=Script([2] * 9, budget=9, max_run=9))
    s.k.run(s.T)
    assert s.ex.ledger.inv.get(INFORMED_OWNER, 0) == 0 and not [1 for t in s.k._q if "Informed" in repr(t)]
    assert not build_plan("no_alpha", SEED, CFG.sim, Perturbation(informed=3.0)).informed


def test_ledger_is_conserved_under_attack():
    r = run_episode(CFG, "thin", SEED, [S4], adversary=make_controller(("random",), 5))
    assert r.book_conserved and r.bots[0].hard_violations == 0 and r.bots[0].violation_events == 0


def test_randomization_is_bounded_deterministic_and_never_edits_the_base():
    before = {k: dict(v) for k, v in REGIMES.items()}
    for b in (TRAIN_BOUNDS, STRESS_BOUNDS):
        for s in range(50):
            p = sample(s, "thin", b)
            assert p == sample(s, "thin", b) and b["vol"][0] <= p.vol <= b["vol"][1] and p.cancel_ms in b["cancel_ms"]
            assert build_plan("thin", s % 3, CFG.sim, p).segments[0]["bg_size"] >= 1
    assert REGIMES == before
    with pytest.raises(ValueError):
        Perturbation(vol=0.0)
