"""Units, signs, rounding and estimator limits, checked against hand values."""
import math
import random

import pytest

from aegismm.agent.features import Features
from aegismm.agent.fillmodel import FillModel, key_of
from aegismm.agent.policies import S1, S2, S3, S4, View, as_terms, legalize
from aegismm.config import AgentCfg
from aegismm.domain import BUY, SELL, BookUpdate
from aegismm.evaluation.metrics import fill_attribution


def view(cfg=None, q=0, mid=100.0, bid=99, ask=101, V=1.0, alpha=0.0, remaining=100.0, loss=None, **kw):
    cfg = cfg or AgentCfg(policy="s3")
    return View(now=0, remaining_s=remaining, mid=mid, bid=bid, ask=ask, bsz=5, asz=5,
                bids=((bid, 5),), asks=((ask, 5),), q=q, V=V, alpha=alpha, n_b=10, n_a=10, fee=0.1,
                cfg=cfg, live_bid=kw.get("live_bid"), live_ask=kw.get("live_ask"),
                loss=loss or (lambda s, d: 0.0), rng=random.Random(0))


def test_spec_hand_example_attribution():
    # buy one lot at 99.99 with midpoint 100.00, later midpoint 99.96, fee 0.002
    a = fill_attribution(0, BUY, 1, 99.99, 100.00, 99.96, 0.002)
    assert a["execution"] == pytest.approx(0.01)
    assert a["revaluation"] == pytest.approx(-0.04)
    assert a["dW"] == pytest.approx(-0.032)


def test_attribution_identity_matches_wealth():
    q, cash, mid = 3, 1000.0, 50.0
    d, v, p, fee, m1 = SELL, 2, 50.5, 0.1, 49.0
    w0 = cash + q * mid
    q2, cash2 = q + d * v, cash - d * v * p - fee
    w1 = cash2 + q2 * m1
    assert fill_attribution(q, d, v, p, mid, m1, fee)["dW"] == pytest.approx(w1 - w0)


def test_reservation_shifts_against_inventory():
    cfg = AgentCfg(policy="s1", h0=2.0, eta=0.5)
    flat, long_ = S1().quote(view(cfg)), S1().quote(view(cfg, q=4))
    assert long_.bid_px < flat.bid_px and long_.ask_px < flat.ask_px   # positive q lowers both
    assert long_.ask_px - long_.bid_px == flat.ask_px - flat.bid_px


def test_rounding_bid_down_ask_up_and_passive():
    v = view(bid=99, ask=101, mid=100.0)
    b, a = legalize(v, 99.4, 100.6)
    assert (b, a) == (99, 101)
    b, a = legalize(v, 101.7, 98.2)       # never cross the touch: passive bid <= ask-1, ask >= bid+1
    assert b <= v.ask - 1 and a >= v.bid + 1 and b < a


def test_as_half_spread_is_half_width_and_zero_risk_limit():
    cfg = AgentCfg(gamma=0.01, k=0.5)
    v = view(cfg, V=0.04, remaining=60.0)
    shift, h, risk = as_terms(v)
    assert risk == pytest.approx(0.01 * 0.04 * 60)
    assert h == pytest.approx(0.5 * risk + math.log(1 + 0.01 / 0.5) / 0.01)
    # small gamma: log term -> 1/k
    tiny = AgentCfg(gamma=1e-9, k=0.5)
    assert as_terms(view(tiny))[1] == pytest.approx(2.0, rel=1e-3)
    q = S2().quote(view(cfg, V=0.04, remaining=60.0))
    assert q.info["half"] == h


def test_s3_widens_only_the_loaded_side_and_respects_min_width():
    cfg = AgentCfg(policy="s3", gamma=0.004, k=0.7, w=1.0, min_width=2.0, L_cap=10.0)
    base = S3().quote(view(cfg, V=0.64, remaining=10.0))
    hurt = S3().quote(view(cfg, V=0.64, remaining=10.0, loss=lambda s, d: 2.0 if s == BUY else 0.0))
    assert hurt.bid_px < base.bid_px and hurt.ask_px == base.ask_px
    # with a rebate-like zero cost and tiny risk the configured minimum width still holds
    cfg2 = AgentCfg(policy="s3", gamma=1e-6, k=100.0, w=0.0, min_width=4.0)
    v = view(cfg2, V=0.0, bid=90, ask=110, mid=100.0)
    v.fee = -0.5
    qq = S3().quote(v)
    assert qq.ask_px - qq.bid_px >= 4


def test_alpha_sign_moves_both_quotes():
    cfg = AgentCfg(policy="s3", w=0.0)
    up = S3().quote(view(cfg, alpha=1.0, remaining=1.0, bid=95, ask=105))
    flat = S3().quote(view(cfg, alpha=0.0, remaining=1.0, bid=95, ask=105))
    assert up.bid_px > flat.bid_px and up.ask_px > flat.ask_px


def test_vol_estimator_uses_time_not_event_count():
    cfg = AgentCfg(vol_dt_s=1.0, vol_half_life_s=5.0, v0=0.0)
    f = Features(cfg)
    t = 0
    for i in range(200):
        t += 1_000_000
        bid = 100 + (1 if i % 2 else 0)            # midpoint alternates by one tick each second
        f.on_book(BookUpdate(t, i, ((bid, 1),), ((bid + 1, 1),)), t)
        f.observe_vol(t)
    assert f.V == pytest.approx(1.0, rel=0.1)   # (1 tick)^2 / 1 s
    before = f.V
    f.observe_vol(t + 100)              # too soon: no new observation, no change
    assert f.V == before


def _decision(f, now, dist=0):
    return f.begin_decision(now, {BUY: dist, SELL: dist})


def test_adverse_estimator_hand_check_and_shrinkage():
    cfg = AgentCfg(horizon_s=1.0, n0=2.0, recency_half_life_s=1e9, L_cap=100.0)
    f = Features(cfg)
    sec = 1_000_000
    # midpoint 100 until a decision at t=1s, a bid fills just after, midpoint falls to 98 by t=2s
    for i in range(0, 3):
        f.on_book(BookUpdate(i * sec // 2, i + 1, ((99, 1),), ((101, 1),)), i * sec // 2)
    rec = _decision(f, sec)
    f.register_fill(rec, BUY, sec + 10_000)
    for i in range(3, 8):
        f.on_book(BookUpdate(i * sec // 2, i + 1, ((97, 1),), ((99, 1),)), i * sec // 2)
    assert f.labelled == 1
    # e = d[(m_H - m0) - alpha0] = (98 - 100) - 0 = -2  -> L = 2 / (n0 + 1)
    assert f.adverse_loss(BUY, 0, 4 * sec) == pytest.approx(2 / 3)
    assert f.adverse_loss(SELL, 0, 4 * sec) == 0.0      # other side untouched


def test_adverse_label_only_resolves_after_horizon():
    cfg = AgentCfg(horizon_s=5.0)
    f = Features(cfg)
    f.on_book(BookUpdate(0, 1, ((99, 1),), ((101, 1),)), 0)
    rec = _decision(f, 1_000_000)
    f.register_fill(rec, SELL, 1_010_000)
    f.on_book(BookUpdate(3_000_000, 2, ((99, 1),), ((101, 1),)), 3_000_000)
    assert f.labelled == 0 and f.open_labels() == 2     # decision label + fill label both pending


def test_spec_identity_buy_at_99_5():
    # buy at 99.5, m0=100, alpha0=0.2, m_H=99, fee 0.1: forecast net edge .6, residual -1.2, markout -.6
    d, p, m0, a0, mh, c = BUY, 99.5, 100.0, 0.2, 99.0, 0.1
    forecast_edge = d * (m0 + a0 - p) - c
    e = d * ((mh - m0) - a0)
    realized = d * (mh - p) - c
    assert forecast_edge == pytest.approx(0.6) and e == pytest.approx(-1.2) and realized == pytest.approx(-0.6)
    assert forecast_edge + e == pytest.approx(realized)


def test_late_label_never_rewinds_the_accumulator_clock():
    f = Features(AgentCfg(recency_half_life_s=10.0))
    f._add_residual(BUY, 0, -1.0, 20_000_000)
    clock = f._adv[(BUY, 0)][3]
    f._add_residual(BUY, 0, -1.0, 5_000_000)            # arrives late, due earlier
    assert f._adv[(BUY, 0)][3] == clock
    assert 1.0 < f._adv[(BUY, 0)][1] < 2.0               # weighted by age, not counted as fresh


def test_n_eff_matches_definition():
    f = Features(AgentCfg(recency_half_life_s=1e9))
    for i in range(4):
        f._add_residual(SELL, 0, 0.5, 1_000_000 * (i + 1))
    st = f.adverse_stats(SELL, 0, 4_000_000)
    assert st["weight"] == pytest.approx(4.0) and st["n_eff"] == pytest.approx(4.0)
    assert st["prior_weight"] == f.cfg.n0


def test_s4_hand_scores():
    # join: 0.6 ticks net at p=0.4 -> 0.24; deeper: 1.4 at 0.1 -> 0.14; +0.8 loss each -> -0.08 and 0.06
    assert 0.4 * 0.6 == pytest.approx(0.24) and 0.1 * 1.4 == pytest.approx(0.14)
    assert 0.4 * (0.6 - 0.8) == pytest.approx(-0.08) and 0.1 * (1.4 - 0.8) == pytest.approx(0.06)


def _trained_model(p_by_dist):
    m = FillModel()
    for side in (BUY, SELL):
        for dist, p in p_by_dist.items():
            for kept in (False, True):
                for _ in range(100):
                    for depth in (0, 2, 9):
                        key = key_of(side, dist, depth, kept)
                        for i in range(10):
                            m.add(key, i < int(p * 10))
    return m


def test_s4_prefers_higher_expected_value_and_falls_back_without_data():
    cfg = AgentCfg(policy="s4", gamma=0.002, min_obs=30, min_gain=0.0)
    model = _trained_model({-1: 0.8, 0: 0.5, 1: 0.2, 2: 0.1})
    v = view(cfg, bid=90, ask=110, mid=100.0, V=0.0)
    q = S4(model).quote(v)
    assert q.bid_px is not None and q.ask_px is not None and q.bid_px < q.ask_px
    pol = S4(FillModel())
    pol.quote(v)
    assert pol.stats().get("fallback_no_support") == 1
    with pytest.raises(ValueError):
        S4(None)                                  # no silent fallback without an explicit opt-in
    assert S4(None, allow_fallback=True).quote(v).bid_px is not None
    # a heavy fill-conditioned loss makes withdrawal beat quoting on that side
    v2 = view(cfg, bid=90, ask=110, mid=100.0, V=0.0, loss=lambda s, d: 50.0 if s == BUY else 0.0)
    q2 = S4(model).quote(v2)
    assert q2.bid_px is None and q2.ask_px is not None


def test_s4_keeps_existing_pair_unless_gain_exceeds_threshold():
    cfg = AgentCfg(policy="s4", gamma=0.002, min_obs=30, min_gain=100.0)
    model = _trained_model({-1: 0.8, 0: 0.5, 1: 0.2, 2: 0.1})
    v = view(cfg, bid=90, ask=110, mid=100.0, V=0.0, live_bid=89, live_ask=111)
    q = S4(model).quote(v)
    assert (q.bid_px, q.ask_px) == (89, 111)


# ---------------------------------------------------------------- Phase 2 hand fixtures (docs/design-history/PHASE_2.md section 3.1)
def test_as_hand_fixture_matches_the_review():
    cfg = AgentCfg(policy="s2", gamma=0.004, k=0.7, tau_cap_s=60.0)
    v = view(cfg, q=5, mid=1000.0, bid=990, ask=1010, V=0.64, remaining=60.0)
    shift, h, risk = as_terms(v)
    assert risk == pytest.approx(0.1536)
    assert 1000.0 - shift == pytest.approx(999.232)
    assert h == pytest.approx(1.501305278659432, abs=1e-12)
    q = S2().quote(v)
    assert (q.bid_px, q.ask_px) == (997, 1001)               # raw 997.7307 / 1000.7333 rounded outward


def test_as_symmetry_limits_and_nonfinite_inputs():
    cfg = AgentCfg(policy="s2", gamma=0.004, k=0.7)
    flat = as_terms(view(cfg, q=0, V=0.64, remaining=60.0))
    assert flat[0] == 0.0
    up, dn = as_terms(view(cfg, q=3, V=0.64, remaining=60.0)), as_terms(view(cfg, q=-3, V=0.64, remaining=60.0))
    assert up[0] == pytest.approx(-dn[0]) and up[1] == pytest.approx(dn[1])
    end = as_terms(view(cfg, q=3, V=0.64, remaining=0.0))              # tau -> 0: no inventory shift, half-spread -> log term
    assert end[0] == 0.0 and end[1] == pytest.approx(math.log1p(0.004 / 0.7) / 0.004)
    bad = S2().quote(view(cfg, V=float("nan")))                         # never an exception, never a NaN price
    assert bad.bid_px is None and bad.ask_px is None
    assert S3().quote(view(AgentCfg(policy="s3"), alpha=float("inf"))).bid_px is None


def test_guarded_reservation_is_monotone_in_inventory_and_withdraws_the_risky_side():
    from aegismm.agent.policies import S3Guarded
    cfg = AgentCfg(policy="s3_guarded", Q=10, k_soft=3.0, z0=0.3, z_hard=0.9, c_vol=0.0, w=0.0, gamma=0.004)
    rs = []
    for q in range(-9, 10):
        out = S3Guarded().quote(view(cfg, q=q, V=0.64, remaining=30.0, bid=980, ask=1020, mid=1000.0))
        rs.append(out.info["r"])
    assert all(a > b for a, b in zip(rs, rs[1:]))                       # strictly decreasing in q
    hi = S3Guarded().quote(view(cfg, q=9, V=0.64, remaining=30.0, bid=980, ask=1020, mid=1000.0))
    assert hi.bid_px is None and hi.ask_px is not None                  # near the limit: only the reducing side quotes
    lo = S3Guarded().quote(view(cfg, q=-9, V=0.64, remaining=30.0, bid=980, ask=1020, mid=1000.0))
    assert lo.ask_px is None and lo.bid_px is not None


@pytest.mark.parametrize("name", ["s0", "s1", "s2", "s3", "s3_guarded"])
@pytest.mark.parametrize("q", [-6, 0, 4])
def test_reported_components_reproduce_the_quote_exactly(name, q):
    """The Inspector draws r -> r' -> r' -/+ edge -> rounded quote from `info`. That is only honest if the
    components rebuild the policy's own unrounded prices for every policy."""
    from aegismm.agent.policies import make_policy
    cfg = AgentCfg(policy=name, gamma=0.008, k=1.0, w=1.0, eta=0.3, h0=1.5, k_soft=3.0, z0=0.1, c_vol=0.5,
                   z_hard=1.0, edge_floor=0.0, L_cap=10.0)
    v = view(cfg, q=q, mid=1000.0, bid=980, ask=1020, V=0.64, remaining=60.0, alpha=0.7,
             loss=lambda s, d: 0.4 if s == BUY else 1.1)
    out = make_policy(name).quote(v)
    e = out.info
    assert e["r_prime"] == pytest.approx(e["r"] - e["soft"] + e["alpha"])
    for side, edge in ((BUY, "bid_edge"), (SELL, "ask_edge")):
        L = e["L_bid"] if side == BUY else e["L_ask"]
        assert e[edge] == pytest.approx(e["half"] + e["fee"] + e["vol"] + e["w"] * L + e["extra"])
    if out.bid_px is not None:                                                  # the guard may withdraw a side
        assert out.bid_px == math.floor(e["r_prime"] - e["bid_edge"] + 1e-9)   # wide book: no clamp, pure rounding
    if out.ask_px is not None:
        assert out.ask_px == math.ceil(e["r_prime"] + e["ask_edge"] - 1e-9)
    assert out.bid_px is not None or out.ask_px is not None
