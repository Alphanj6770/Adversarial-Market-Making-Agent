"""Export a single simulated episode bundle for the AegisMM Inspector UI."""
from __future__ import annotations

import dataclasses
import json
import platform
import sys
from bisect import bisect_right
from pathlib import Path

from .. import __version__
from ..agent.bundle import load_bundle
from ..agent.catalog import ACTION_IDS
from ..agent.fillmodel import FillModel
from ..config import Config, config_hash, to_jsonable, with_sim
from ..domain import US
from ..sim.book import Book, VenueLedger
from ..sim.scenarios import build_plan
from . import metrics
from .replay import replay_log
from .runner import BOT_OWNER0, BotSpec, run_episode, single


def _code_hash() -> str:
    import hashlib

    h = hashlib.sha256()
    pkg_root = Path(__file__).resolve().parents[1]
    for p in sorted(pkg_root.rglob("*.py")):
        h.update(p.read_bytes())
    return h.hexdigest()[:16]


def quote_steps(d: dict) -> list[dict] | None:
    """Ready-to-draw rows explaining a quote in ticks, from the policy's own logged components
    (`policies.components`): midpoint -> reservation r' -> per side half, fee, vol, w*L, extra -> unrounded -> posted.
    None when the decision has no price components (S4 actions, no quote)."""
    e = d.get("edges") or {}
    if "r_prime" not in e or d.get("mid") is None:
        return None
    rows = [{"label": "midpoint m", "side": None, "delta": None, "value": d["mid"]},
            {"label": "inventory term", "side": None, "delta": e["r"] - d["mid"], "value": e["r"]}]
    if e.get("soft"):
        rows.append({"label": "guard penalty", "side": None, "delta": -e["soft"], "value": e["r"] - e["soft"]})
    rows.append({"label": "forecast alpha", "side": None, "delta": e["alpha"], "value": e["r_prime"]})
    for side, sg, L, posted in (("bid", -1, e["L_bid"], d.get("desired_bid")), ("ask", 1, e["L_ask"], d.get("desired_ask"))):
        v = e["r_prime"]
        for label, x in (("half-width h", e["half"]), ("maker fee c", e["fee"]), ("volatility term", e["vol"]),
                         ("fill-conditioned loss w*L", e["w"] * L), ("widen to min width", e["extra"])):
            if x:
                v += sg * x
                rows.append({"label": label, "side": side, "delta": sg * x, "value": v})
        raw = e["r_prime"] + sg * e[f"{side}_edge"]
        rows.append({"label": "unrounded", "side": side, "delta": None, "value": raw})
        rows.append({"label": "posted" if posted is not None else "not quoted", "side": side,
                     "delta": (posted - raw) if posted is not None else None, "value": posted})
    return rows


def rl_choice(e: dict, gated: bool, ids: tuple) -> dict | None:
    """The learned policy's decision, ready to display: every distinct option it could pick, its score, and what S4 would
    have done. With a gate the score is the estimated advantage over S4's action (ticks, after the disagreement penalty);
    without one it is the estimated value of the action."""
    if "id" not in e or "mask" not in e:
        return None
    inc, scores = e.get("incumbent", -1), e.get("scores")
    relative = gated and inc >= 0
    return {"action": ids[e["id"]], "incumbent": ids[inc] if inc >= 0 else None,
            "overridesIncumbent": inc >= 0 and e["id"] != inc,
            "scoreKind": "advantage_over_incumbent" if relative else "value",
            "options": [{"action": ids[i], "score": scores[i] if scores else None, "chosen": i == e["id"],
                         "isIncumbent": i == inc} for i in e["mask"]]}


def _git_state() -> dict:
    from ..cli import git_state          # lazy: cli imports this module
    return git_state()


def _mid_at(mid_ts: list[int], mid_val: list[float | None], t_us: int) -> float | None:
    i = bisect_right(mid_ts, t_us)
    return mid_val[i - 1] if i else None


def _build_cid_to_decision(decisions: list[dict], engine) -> dict[int, int]:
    """Map each order the engine created to the decision that submitted it, using the order's own send time
    (an order is created at its decision's timestamp). Orders adopted from a snapshot have no decision (-1)."""
    by_time = {d["t"]: i for i, d in enumerate(decisions) if "SubmitOrder" in d.get("acts", [])}
    if engine is None:
        return {}
    return {cid: by_time[o.sent_ts] for cid, o in engine.orders.orders.items()
            if not o.adopted and o.sent_ts in by_time}


def _replay_series_and_quotes(
    events_path: Path,
    cfg: Config,
    plan,
    owner: int,
    duration_s: float,
) -> tuple[list[dict], list[int], list[float | None], list[tuple]]:
    """Replay events.jsonl to build exact 1s venue samples, quote lifetimes, and midpoint timeline."""
    inst = cfg.instrument
    book = Book(inst)
    ledger = VenueLedger(inst)
    T_us = int(duration_s * US)
    sample_us = cfg.sim.sample_ms * 1000
    final_cancel_us = int(cfg.agent.final_cancel_s * US)
    init_cash_sub = cfg.sim.initial_cash_sub

    mid_ts: list[int] = []
    mid_val: list[float | None] = []
    last_top: tuple | None = None
    last_mid: float | None | str = "unset"

    def publish_book(now_us: int) -> None:
        nonlocal last_top, last_mid
        bids, asks = book.depth(3)
        top = (bids, asks)
        if top != last_top:
            last_top = top
            mid = (bids[0][0] + asks[0][0]) / 2 if (bids and asks) else None
            if mid != last_mid:
                last_mid = mid
                mid_ts.append(now_us)
                mid_val.append(mid)

    sample_times = list(range(sample_us, T_us, sample_us))
    sample_idx = 0
    series_rows: list[dict] = []

    def emit_samples_before(next_t_us: int) -> None:
        nonlocal sample_idx
        while sample_idx < len(sample_times) and sample_times[sample_idx] <= next_t_us:
            st = sample_times[sample_idx]
            sample_idx += 1
            m = _mid_at(mid_ts, mid_val, st)
            inv = ledger.inv[owner]
            eq = ((ledger.cash[owner] - init_cash_sub) / inst.subticks + inv * m) if m is not None else None
            bsd, asd = book.owner_sides(owner)
            elig = st < (T_us - final_cancel_us)
            series_rows.append(
                {
                    "t": st / US,
                    "mid": m,
                    "equity": eq,
                    "inventory": inv,
                    "bothLive": bool(bsd and asd),
                    "eligible": bool(elig),
                    "regime": plan.params_at(st)["name"],
                }
            )

    active_quotes: dict[int, dict] = {}
    quotes: list[dict] = []
    agent_fills: list[tuple] = []

    with open(events_path) as f:
        for raw in f:
            row = json.loads(raw)
            kind = row[1]
            if kind != "cmd":
                continue
            _, _, now_us, op, cmd_owner, cid, side, price, qty, flag = row
            if now_us < T_us:
                emit_samples_before(now_us - 1)
            else:
                emit_samples_before(T_us)

            if op == "limit":
                ok, _, fills = book.limit(cmd_owner, cid, side, price, qty, bool(flag))
                if ok and cmd_owner == owner:
                    o = book.orders[(cmd_owner, cid)]
                    q_rec = {
                        "t0": now_us / US,
                        "t1": now_us / US,
                        "side": side,
                        "price": price,
                        "qty": qty,
                        "cid": cid,
                        "outcome": "filled" if o.rem == 0 else "open",
                    }
                    if o.rem == 0:
                        quotes.append(q_rec)
                    else:
                        active_quotes[cid] = q_rec
            elif op == "ioc":
                _, _, fills = book.ioc(cmd_owner, cid, side, qty, None if price < 0 else price)
            elif op == "cancel":
                ok, _ = book.cancel(cmd_owner, cid)
                fills = []
                if ok and cmd_owner == owner and cid in active_quotes:
                    q_rec = active_quotes.pop(cid)
                    if now_us < T_us:
                        q_rec["t1"] = now_us / US
                        q_rec["outcome"] = "cancelled"
                    else:
                        q_rec["t1"] = T_us / US
                        q_rec["outcome"] = "open"
                    quotes.append(q_rec)
            else:
                fills = []

            mid_idx = len(mid_ts)
            for fl in fills:
                ledger.apply(fl)
                m = fl.maker
                if m.owner == owner:
                    agent_fills.append(
                        (now_us, m.side, fl.price, fl.qty, fl.maker_fee_sub, 1, m.cid, fl.fill_id, mid_idx)
                    )
                    if m.cid in active_quotes and m.rem == 0:
                        q_rec = active_quotes.pop(m.cid)
                        q_rec["t1"] = now_us / US
                        q_rec["outcome"] = "filled"
                        quotes.append(q_rec)
                if fl.taker_owner == owner:
                    agent_fills.append(
                        (
                            now_us,
                            fl.taker_side,
                            fl.price,
                            fl.qty,
                            fl.taker_fee_sub,
                            0,
                            fl.taker_cid,
                            fl.fill_id,
                            mid_idx,
                        )
                    )
            if now_us < T_us:
                publish_book(now_us)

    emit_samples_before(T_us)
    for cid in sorted(active_quotes):
        q_rec = active_quotes[cid]
        q_rec["t1"] = T_us / US
        q_rec["outcome"] = "open"
        quotes.append(q_rec)

    quotes.sort(key=lambda q: (q["t0"], q["cid"]))
    return series_rows, mid_ts, mid_val, agent_fills, quotes


def export_episode(
    cfg: Config,
    regime: str,
    seed: int,
    policy: str,
    out_dir: str | Path,
    bundle_path: str | Path | None = None,
    episode_s: float | None = None,
    force: bool = False,
) -> dict:
    """Run one deterministic episode and write the complete Inspector episode bundle."""
    if episode_s is not None:
        cfg = with_sim(cfg, episode_s=episode_s)

    fill_model: FillModel | None = None
    rl = None
    if bundle_path:
        loaded = load_bundle(bundle_path, cfg.instrument)
        if policy is not None and policy != loaded.policy_id:
            raise ValueError(f"--policy {policy} contradicts the bundle's policy {loaded.policy_id}")
        policy = loaded.policy_id
        agent_cfg = dataclasses.replace(loaded.agent, log_decisions=True, check_invariants=True)
        fill_model, rl = loaded.fill_model, loaded.rl
    else:
        policy = policy or "s3"
        if policy in ("s4", "s4_joint"):
            raise ValueError(f"{policy} needs --bundle with a fitted fill model (no silent S3 fallback)")
        agent_cfg = dataclasses.replace(cfg.agent, policy=policy, log_decisions=True, check_invariants=True)

    spec = BotSpec(name=policy.upper() if policy != "idle" else "idle", cfg=agent_cfg, fill_model=fill_model, rl=rl)

    out = Path(out_dir)
    if out.exists() and any(out.iterdir()) and not force:
        raise FileExistsError(f"{out} is not empty; pass --force to overwrite an existing export")
    out.mkdir(parents=True, exist_ok=True)
    events_path = out / "events.jsonl"

    r = run_episode(cfg, regime, seed, [spec], record_path=str(events_path), keep_engines=True)
    br = r.bots[0]
    decisions = br.engine.decision_log if br.engine else []

    with open(out / "decisions.jsonl", "w") as f:
        for d in decisions:
            e = d.get("edges") or {}
            d = {**d, "quoteSteps": quote_steps(d),
                 "s4Choice": ({"bid": e["acts"][0], "ask": e["acts"][1], "expectedValue": e.get("G")}
                              if e.get("policy") == "s4" and e.get("acts") else None)}
            if rl is not None:
                d["rlChoice"] = rl_choice(e, rl.gate is not None, ACTION_IDS[rl.kind])
            f.write(json.dumps(d, default=str) + "\n")

    rep = replay_log(events_path, cfg, r.digest, require_digest=True)
    plan = build_plan(regime, seed, cfg.sim)
    duration_s = float(cfg.sim.episode_s)
    T_us = int(duration_s * US)

    series_rows, mid_ts, mid_val, agent_fills, quotes = _replay_series_and_quotes(
        events_path, cfg, plan, BOT_OWNER0, duration_s
    )

    series_json = {
        "t": [row["t"] for row in series_rows],
        "mid": [row["mid"] for row in series_rows],
        "equity": [row["equity"] for row in series_rows],
        "inventory": [row["inventory"] for row in series_rows],
        "bothLive": [row["bothLive"] for row in series_rows],
        "eligible": [row["eligible"] for row in series_rows],
        "regime": [row["regime"] for row in series_rows],
    }

    cid_to_dec = _build_cid_to_decision(decisions, br.engine)
    inst = cfg.instrument
    horizons = (1, 5, 10)
    fills_out = []
    for ts, side, price, qty, fee_sub, _maker, cid, fill_id, mid_idx in agent_fills:
        pre_mid = mid_val[mid_idx - 1] if mid_idx > 0 else None
        markout_map: dict[str, dict | None] = {}
        for h in horizons:
            h_key = str(h)
            if ts + h * US > T_us or pre_mid is None:
                markout_map[h_key] = None
                continue
            m1 = _mid_at(mid_ts, mid_val, ts + h * US)
            if m1 is None:
                markout_map[h_key] = None
            else:
                markout_map[h_key] = {
                    "signedMove": side * (m1 - pre_mid),
                    "markout": side * (m1 - price),
                    "netMarkoutPerLot": side * (m1 - price) - fee_sub / inst.subticks / qty,
                }
        fills_out.append(
            {
                "id": fill_id,
                "t": ts / US,
                "side": side,
                "price": price,
                "qty": qty,
                "feeTicks": fee_sub / inst.subticks,
                "preMid": pre_mid,
                "executionEdge": side * qty * (pre_mid - price) if pre_mid is not None else None,
                "markout": markout_map,
                "decisionIndex": cid_to_dec.get(cid, -1),
            }
        )

    attr_raw = br.attribution
    residual = attr_raw.get("residual")
    if residual is None or not attr_raw.get("complete", True):
        raise ValueError("attribution is incomplete (inventory but no valid mark); refusing to export a fake zero residual")
    fills_json = {
        "fills": fills_out,
        "attribution": {
            "execution": attr_raw["execution"],
            "fees": attr_raw["fees"],
            "revaluation": attr_raw["revaluation"],
            "firstMark": attr_raw.get("first_mark", 0.0),
            "wealth": attr_raw["wealth"],
            "residual": residual,
        },
        "liquidation": {
            "pnlLiquidated": br.pnl_liquidated,
            "unliquidated": br.unliquidated,
            "stressAdj": br.stress_adj,
            "terminalPnl": br.pnl,
            "unwindCost": attr_raw["wealth"] - br.pnl,
        },
    }

    quotes_json = {"quotes": quotes}

    n_steps = min(len(plan.F), int(T_us // plan.step_us) + 1)
    episode_json = {
        "regime": regime,
        "seed": seed,
        "policy": br.policy,
        "durationSec": duration_s,
        "digest": r.digest,
        "replayOk": bool(rep["ok"]),
        "hardViolations": br.hard_violations,
        "gateViolations": br.gate_violations,
        "counters": dict(br.counters),
        "Q": agent_cfg.Q,
        "tickValue": inst.tick_value,
        "hiddenFundamental": {
            "t": [i * plan.step_us / US for i in range(n_steps)],
            "F": [round(plan.F[i], 6) for i in range(n_steps)],
            "burst": [bool(plan.burst_steps[i]) for i in range(n_steps)],
        },
    }

    manifest_json = {
        "kind": "episode",
        "version": __version__,
        "code_hash": _code_hash(),
        "config_hash": config_hash(cfg),
        "seeds": {"regime": regime, "seed": seed},
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "config": to_jsonable(dataclasses.replace(cfg, agent=agent_cfg)),
        "log_digest": r.digest,
        **_git_state(),
        "policy_source": str(bundle_path) if bundle_path else "built-in defaults (untuned)",
    }

    (out / "series.json").write_text(json.dumps(series_json))
    (out / "fills.json").write_text(json.dumps(fills_json, indent=2))
    (out / "quotes.json").write_text(json.dumps(quotes_json))
    (out / "episode.json").write_text(json.dumps(episode_json))
    (out / "manifest.json").write_text(json.dumps(manifest_json, indent=2, default=str))

    return {
        "out": str(out),
        "regime": regime,
        "seed": seed,
        "policy": br.policy,
        "fills": len(fills_out),
        "decisions": len(decisions),
        "quotes": len(quotes),
        "replayOk": bool(rep["ok"]),
        "digest": r.digest,
        "residual": fills_json["attribution"]["residual"],
        "hardViolations": br.hard_violations,
        "invariantViolations": br.violation_events,
        "invariantChecks": br.invariant_checks,
    }
