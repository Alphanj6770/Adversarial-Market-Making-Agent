"""Phase 4 section of the frontend data contract, written to data/phase4/.

Every number is copied from results/phase4/main or computed here from its stored rows, so a UI only displays. Sentences
are assembled from those numbers; none is written for a particular outcome. Field reference: docs/FRONTEND_DATA_PHASE4.md.
"""
from __future__ import annotations

import json
import math
import tempfile
from pathlib import Path

from .evaluation.exporter import export_episode
from .evaluation.flow_sweep import BACKGROUND, CORE, STRUCTURAL
from .evaluation.p4_stats import select
from .frontend_phase3 import BEHAVIOURS, _behaviour_segments, _histogram, _quantiles, _read, _write
from .sim.scenarios import TUNE_REGIMES

SCHEMA_VERSION = 1
CAND = "p4"
KIND = {"s5h": "learned", "s6r": "learned", "s7": "learned", CAND: "learned", "s4_tuned": "analytical", "s4_joint": "analytical",
        "s2_fee": "analytical", "tight": "rule", "improver": "rule", "refill": "rule", "val_s0": "rule", "val_s1": "rule"}
NAMES = {
    "s5h": ("S5H", "Incumbent: five-network Double DQN gated around S4, frozen in Phase 3."),
    "s6r": ("S6R", "Mean of five networks trained in randomized markets, frozen in Phase 3."),
    "s7": ("S7", "S5H trained against a pool of rivals, frozen in Phase 3."),
    "s4_tuned": ("S4 tuned", "Candidate scorer re-tuned in Phase 3."), "s4_joint": ("S4", "Candidate scorer frozen in Phase 2."),
    "s2_fee": ("S2", "Avellaneda-Stoikov quotes with fees, frozen in Phase 2."),
    "tight": ("Tight rival", "Fixed symmetric quotes one tick from the midpoint."),
    "improver": ("Improver", "Rival that undercuts the best price by one tick when a margin remains. Never seen in training."),
    "refill": ("Refill responder", "Rival that quotes where public replenishment looks weak. Never seen in training."),
    "val_s0": ("Wide rival", "Fixed symmetric quotes, validation only."), "val_s1": ("Skewing rival", "Inventory-skewed quotes, validation only."),
}
CELL_TEXT = {
    "pi0": "No informed traders", "pi05": "5% informed attempts", "pi20": "20% informed attempts (reference)", "pi50": "50% informed attempts",
    "noisy_signal": "Noisy private signal (SD 1.5 ticks)", "size3": "Orders of 3 lots", "slow_signal": "Private signal 300 ms old",
    "slow_cancel": "Our cancels 300 ms slower", "pi50_slow_cancel": "50% informed and slow cancels", "volatile": "Twice the volatility",
    "thin_book": "40% of the book depth", "queue_pressure": "Queue-pressure regime", "trending": "Trend regime",
    "qp_pi50": "Queue pressure, 50% informed", "qp_size3": "Queue pressure, orders of 3 lots", "qp_cancel500": "Queue pressure, cancels 500 ms slower",
    "qp_all": "Queue pressure, all three shocks", "jr_base": "Jump-reversal regime", "jr_lag300": "Jump reversal, signal 300 ms old",
}
CLAUSES = {
    "zero_safety_failures": "Safety failures", "randomized_gain": "Mean gain, randomized markets", "interval_above_zero": "Lower end of the interval",
    "nominal_not_worse": "Mean difference, nominal markets", "positive_means": "Mean P&L, randomized / nominal", "J": "Risk-adjusted score J",
    "tail": "Mean of the worst 5% of episodes", "inventory": "RMS inventory", "uptime": "Time with both quotes live", "volume": "Lots traded per episode",
    "decision_p99": "Decision time, p99", "common_rival_wealth": "Own P&L against the tight rival", "common_rival_wins": "Win share against the tight rival",
}
EST = {"fill_model": "Counted table (in use)", "refill_b0.25": "Table, refill shift 0.25", "refill_b0.5": "Table, refill shift 0.5",
       "hazard": "Queue-aware hazard", "hazard_with_rival": "Hazard, rival data added"}
TOX = {"residual_L": "Expected-loss table (in use)", "abs_flow": "Size of recent flow", "signed_flow": "Flow against our side",
       "filter": "Trade-sign filter", "logistic": "Logistic model", "none": "Constant"}
ORDER = ("s5h", CAND, "s6r", "s4_tuned", "s4_joint", "s2_fee", "s7", "tight", "improver", "refill")    # display order everywhere
SPLIT_CLASS = {"debug": "debug", "train": "training", "fit": "estimation", "holdout": "estimation", "select": "selection", "validate_b": "validation",
               "pilot": "exploratory", "validate": "validation", "replicas": "training", "locked": "confirmatory", "locked_b": "confirmatory",
               "flow": "descriptive", "match": "descriptive", "load": "engineering"}
METRICS = ("mean", "median", "sd", "es5", "loss_frac", "J", "rms", "max_q", "int_q2", "max_dd", "uptime", "fills", "lots", "fees", "width",
           "messages", "messages_per_fill", "fill_per_order", "f_edge", "f_reval", "f_liq", "pub_edge_lot", "pm0.25_lot", "pm1_lot", "pm5_lot")
EPISODE_REGIMES = ("balanced", "trend")           # fixed rule, as in Phase 3: first seed, one calm and one trending regime


def ordered(names) -> list[str]:
    return sorted(names, key=ORDER.index)


def s1(x: float, d: int = 1) -> str:
    return f"{x:+.{d}f}"


def interval(c: dict, d: int = 1) -> str:
    return f"{s1(c['mean'], d)} ticks ({100 * c['level']:g}% interval {s1(c['lo'], d)} to {s1(c['hi'], d)}, {c['n_seeds']} seeds)"


def reading(c: dict) -> str:
    return "higher" if c["lo"] > 0 else "lower" if c["hi"] < 0 else "inconclusive"


def contrast(c: dict, label: str | None = None) -> dict:
    return {**c, "label": label or f"{name(c['a'])} - {name(c['b'])}", "reading": reading(c)}


def name(n: str) -> str:
    return NAMES[n][0] if n in NAMES else "Challenger" if n == CAND else n


# ====================================================================== gates
def clause_rows(g: dict, limits: dict) -> list[dict]:
    """Observed and required value of every gate clause. A clause without a display rule is an error, not a silent gap."""
    c, i, V = g["candidate"], g["incumbent"], g["values"]
    R, N = V["randomized"], V["nominal"]
    cr, rows = g["common_rival"], []
    f1, f2 = lambda x: f"{x:+.1f}", lambda x: f"{x:.2f}"
    for k, ok in g["clauses"].items():
        base, _, panel = k.rpartition("_")
        if panel in V and base in ("J", "tail", "inventory", "uptime", "volume"):
            a, b = V[panel][c], V[panel][i]
            obs, req, unit = {
                "J": lambda: (f1(a["J"]), f"at least {f1(b['J'])}", "ticks"),
                "tail": lambda: (f1(a["es5"]), f"at least {f1(max(limits['es5_floor'], b['es5'] - limits['es5_margin']))}", "ticks"),
                "inventory": lambda: (f2(a["rms"]), f"at most {f2(min(limits['rms_cap'], b['rms'] + limits['rms_margin']))}", "lots"),
                "uptime": lambda: (f"{a['uptime']:.1%}", f"at least {max(limits['uptime_floor'], limits['activity'] * b['uptime']):.1%}", ""),
                "volume": lambda: (f2(a["lots"]), f"at least {f2(limits['activity'] * b['lots'])}", "lots")}[base]()
            label = f"{CLAUSES[base]}, {panel}"
        else:
            label = CLAUSES[k]
            obs, req, unit = {
                "zero_safety_failures": lambda: ("0" if ok else "more than 0", "0", ""),
                "randomized_gain": lambda: (f"{g['randomized']['mean']:+.2f}", f"at least {limits['min_gain']:+.1f}", "ticks"),
                "interval_above_zero": lambda: (f"{g['randomized']['lo']:+.2f}", "above 0", "ticks"),
                "nominal_not_worse": lambda: (f"{g['nominal']['mean']:+.2f}", f"at least {limits['min_nominal']:+.1f}", "ticks"),
                "positive_means": lambda: (f"{f1(R[c]['mean'])} / {f1(N[c]['mean'])}", "both positive", "ticks"),
                "decision_p99": lambda: (f"{g['p99_us'] / 1000:.2f}", f"at most {limits['p99_us'] / 1000:.2f}", "ms"),
                "common_rival_wealth": lambda: (f1(cr[c]["own"]), "above 0", "ticks"),
                "common_rival_wins": lambda: (f"{cr[c]['win_frac']:.1%}", f"at least {cr[i]['win_frac'] - limits['win_margin']:.1%}", "")}[k]()
        rows.append({"id": k, "label": label, "observed": obs, "required": req, "unit": unit if req[-1].isdigit() else "", "pass": ok})
    return rows


def study_block(k: str, rep: dict, val: dict, limits: dict) -> dict:
    s = rep["studies"][k]
    out = {"id": k, "title": {"a": "Study A: S6R against S5H", "b": "Study B: new learner against S5H"}[k],
           "question": {"a": "Does the frozen policy trained in randomized markets beat the incumbent in randomized markets?",
                        "b": "Does the best of the newly trained policies beat the incumbent in randomized markets?"}[k],
           "candidate": s["candidate"], "incumbent": "s5h", "level": s["level"], "opened": s["opened"], "reason_closed": s.get("reason"),
           "validation": {"split": val["split"], "pass": val["gate"]["pass"], "clauses": clause_rows(val["gate"], limits),
                          "randomized": contrast(val["gate"]["randomized"]), "nominal": contrast(val["gate"]["nominal"]),
                          "others": [contrast(c) for c in val["other_contrasts"]]},
           "promoted": bool(s.get("gate", {}).get("pass")), "locked": None}
    if s["opened"]:
        out["locked"] = {"split": {"a": "locked", "b": "locked_b"}[k], "pass": s["gate"]["pass"], "clauses": clause_rows(s["gate"], limits),
                         "randomized": contrast(s["primary"]), "nominal": contrast(s["nominal_difference"]),
                         "secondary": [contrast(c) for c in s["secondary"]], "tail_and_objective": s["tail_and_objective_difference"],
                         "training_support": s["training_support"]}
    S = s["summary"] if s["opened"] else val["summary"]
    out["summary_split"] = out["locked"]["split"] if s["opened"] else val["split"]
    out["rows"] = [{"policy": n, "panel": p, **metric_row(S[p][n])} for p in ("rand", "nom") for n in ordered(S[p])]
    out["by_regime"] = s.get("by_regime")
    out["worst_case"], out["worst_case_difference"] = s.get("kl_worst_mean"), s.get("kl_worst_difference")
    return out


def metric_row(s: dict) -> dict:
    return {"episodes": s["episodes"], "seeds": s["seeds"], **{m.replace(".", "_"): s[m] for m in METRICS}, "unsafe": sum(s["unsafe"].values())}


# ====================================================================== distributions
def distributions(rows: list[dict], panel: str, names) -> dict:
    """Histograms over episodes: P&L, RMS inventory and largest position, plus quantiles."""
    R = {n: select(rows, panel=panel, policy=n) for n in names}

    def block(key, width):
        lo = width * math.floor(min(r[key] for v in R.values() for r in v) / width)
        hi = max(r[key] for v in R.values() for r in v)
        k = max(1, int((hi - lo) // width) + 1)
        return {"bin_width": width, "bin_start": [lo + i * width for i in range(k)],
                "counts": {n: _histogram([r[key] for r in v], lo, width, k) for n, v in R.items()},
                "quantiles": {n: _quantiles([r[key] for r in v]) for n, v in R.items()}}
    return {"pnl": block("pnl", 20.0), "rms_inventory": block("rms", 0.25), "max_inventory": block("max_q_event", 1.0)}


def pareto(points: list[dict], risk: str) -> None:
    """Marks points that no other point beats on both mean and risk (smaller is better for `risk`)."""
    for p in points:
        p[f"efficient_{risk}"] = not any(q["mean"] >= p["mean"] and q[risk] <= p[risk] and (q["mean"], q[risk]) != (p["mean"], p[risk]) for q in points)


def risk_block(rep: dict, rows: dict, vals: dict) -> dict:
    s = {k: rep["studies"][k] for k in "ab"}
    out = {"panels": []}
    for k, tag, v in (("a", "locked", "validate_a"), ("b", "locked_b", "validate_b")):
        use = tag if s[k]["opened"] else v
        S = s[k]["summary"] if s[k]["opened"] else vals[k]["summary"]
        for p in ("rand", "nom"):
            pts = [{"policy": n, **{m: S[p][n][m] for m in ("mean", "es5", "sd", "rms", "max_dd", "J", "uptime")}, "tail_loss": -S[p][n]["es5"]} for n in ordered(S[p])]
            pareto(pts, "tail_loss")
            pareto(pts, "rms")
            out["panels"].append({"study": k, "split": use, "panel": p, "points": pts, "distribution": distributions(rows[use], f"{use}_{p}", ordered(S[p]))})
        deg = [{"policy": n, "nominal": S["nom"][n]["mean"], "randomized": S["rand"][n]["mean"], "change": S["rand"][n]["mean"] - S["nom"][n]["mean"],
                "nominal_es5": S["nom"][n]["es5"], "randomized_es5": S["rand"][n]["es5"]} for n in ordered(S["nom"])]
        out.setdefault("degradation", {})[k] = {"split": use, "rows": deg}
    return out


# ====================================================================== controlled flow, competition
def flow_out(rep: dict) -> dict:
    F, defs = rep["flow"], {c.name: c for c in CORE + BACKGROUND + STRUCTURAL}
    used = list(dict.fromkeys(r["cell"] for r in F["cells"]))
    cells = [{"name": c, "label": CELL_TEXT[c], "group": "core" if defs[c] in CORE else "background" if defs[c] in BACKGROUND else "structural",
              **{k: getattr(defs[c], k) for k in ("pi", "rate", "sd", "qty", "lag_ms", "cancel_ms", "regime", "vol", "size")}} for c in used]
    rows = [{"cell": r["cell"], "policy": r["policy"], **{k: r[k] for k in ("mean", "es5", "J", "rms", "uptime", "width", "lots", "f_edge", "f_reval", "f_liq",
                                                                      "wealth_per_100_attempts")},
             "by_class": {c: {k.replace(".", "_"): v for k, v in r["by_class"][c].items()} for c in ("informed", "noise", "background")}} for r in F["cells"]]
    rows.sort(key=lambda r: (used.index(r["cell"]), ORDER.index(r["policy"])))
    return {"cells": cells, "policies": ordered({r["policy"] for r in F["cells"]}), "rows": rows, "effects": F["effects"],
            "edge_change_pi0_to_pi50": F["edge_change_pi0_to_pi50"],
            "note": "Trader type, the true value and attempted orders exist only inside the simulator. The deployed policy never sees them."}


def competition_out(rep: dict) -> dict:
    C = rep["competition"]
    return {"names": ordered(C["names"]), "payoff": C["payoff"], "head_to_head": sorted(C["head_to_head"], key=lambda h: (ORDER.index(h["a"]), ORDER.index(h["b"]))), "ranking": C["ranking"], "rank_changes_with_rule": C["rank_changes_with_rule"],
            "dominated": C["dominated"], "game": C["game"], "latency": C["latency"], "three_way": C["three_way"], "unsafe": {n: sum(v.values()) for n, v in C["unsafe"].items()},
            "unseen": [n for n in ("improver", "refill") if n in C["names"]], "regimes": ["balanced", "trend", "thin", "queue_pressure"],
            "note": "Both bots trade in the same market against the same background. Outcomes are a general-sum game: one bot's gain is not the other's loss. "
                    "The official tournament rules are not known, so three ranking rules are shown."}


# ====================================================================== estimators and ablations
def estimators_out(est: dict, eco: dict) -> dict:
    fill = {s: {"n": c["n"], "models": [{"id": m, "label": EST[m], "brier": c[m]["brier"], "log_loss": c[m]["log_loss"], "ece": c[m]["ece"],
                                         "mean_predicted": c[m]["mean_predicted"], "observed": c[m]["observed"], "deciles": c[m]["deciles"],
                                         "strata": c[m]["strata"], "brier_difference": c[m].get("brier_minus_fill_model")} for m in c if m != "n"]}
            for s, c in est["fill"].items()}
    T = est["toxicity"]
    tox = {**{k: T[k] for k in ("events_fit", "events_holdout", "prevalence", "mean_loss", "rho")}, "horizon_s": est["horizon_s"],
           "models": [{"id": m, "label": TOX[m], **v} for m, v in T["estimators"].items()]}
    panels = {u: [{"id": n, "reference": eco["reference"][b["group"]], "group": b["group"], **{k: b[k] for k in ("mean", "es5", "J", "rms", "uptime", "lots", "max_q")},
                   "vs_reference": contrast(b["vs_reference"], f"{n} - {eco['reference'][b['group']]}") if b["vs_reference"] else None}
                  for n, b in P.items()] for u, P in eco["panels"].items()}
    return {"fit_seeds": est["fit_seeds"], "holdout_seeds": est["holdout_seeds"], "window_s": est["window_s"], "fill": fill, "queue": est["queue"],
            "incidence": est["incidence"], "joint": est["joint"],
            "sizes": [{"policy": f"size:{z}", "order_lots": int(n), **v} for z, b in est["sizes"].items() for n, v in b.items()], "toxicity": tox, "intensity": est["intensity"], "economic": {"split": eco["split"], "panels": panels},
            "labels": {"s4:base": "S4 tuned, unchanged", "s4:loss_zero": "No expected-loss term", "s4:loss_flow": "Loss from recent flow", "s4:loss_logistic": "Loss from the logistic model",
                       "s4:alpha_zero": "No price forecast", "s4:no_forecast": "No price forecast, loss relearned without it", "s4:alpha_filter": "Forecast from the trade-sign filter", "s4:refill_b0.25": "Refill shift 0.25",
                       "s4:refill_b0.5": "Refill shift 0.5", "s4:hazard": "Queue-aware fill hazard",
                       **{f"glft:{g}": f"Closed-form quotes, risk aversion {g}" for g in (0.001, 0.004, 0.01)},
                       **{f"s4:gamma{g}": f"S4 tuned, risk aversion {g}" for g in (0.001, 0.004, 0.01)},
                       "s5h:base": "S5H, unchanged", "s5h:no_inventory": "Without inventory and limits", "s5h:no_clock": "Without the clock",
                       "s5h:no_moves": "Without past price moves", "s5h:no_book": "Without spread and depth", "s5h:no_signals": "Without flow, forecast and loss",
                       "s5h:no_volatility": "Without volatility", "s5h:no_orders": "Without own orders", "s5h:no_transport": "Without message age and fill rate",
                       "s5h:no_children": "Without the strategies' quotes", "s5h:ban_one_sided": "No one-sided quotes", "s5h:ban_width": "No wider or tighter S2",
                       "s5h:ban_forecast": "No forecast strategies (S3)", "s5h:ban_s2_family": "No S2 strategies", "s5h:ban_keep": "No explicit keep",
                       **{f"size:{a}-{b}": f"S2: {a} lot{'s' * (a > 1)} to add risk, {b} to reduce it" for a, b in ((1, 1), (1, 2), (2, 2), (1, 3))}}}


# ====================================================================== training and selection
def training_out(tr: dict, sel: dict, arms: dict, reps_locked=None) -> dict:
    table = {r["name"]: r for r in sel["table"]}
    score = lambda r: {"J": r["J"], "feasible": not r["infeasible"], **{f"{u}_{m}": r[k][m] for u, k in (("nominal", "none"), ("randomized", "train"))
                                                                  for m in ("mean", "es5", "rms", "uptime", "lots")}}
    out = []
    for a, reps in tr.items():
        singles = [table[f"{a}:single{i}"]["J"] for i in range(len(reps))]
        out.append({"arm": a, "reference": arms[a].reference, "question": arms[a].question[0].upper() + arms[a].question[1:], "learner": arms[a].learner, "winner": sel["winners"].get(a),
                    "is_champion": a == sel["champion"], "best_J": table[sel["winners"][a]]["J"] if a in sel["winners"] else None,
                    "single_J": singles, "cpu_hours": sum(r["wall_s"] for r in reps) / 3600, "steps": sum(r["steps"] for r in reps),
                    "invalid_episodes": sum(r["invalid_episodes"] for r in reps),
                    "replicas": [{"replica": r["replica"], "seed": r["seed"], "wall_s": r["wall_s"],
                                  "curve": [{"episode": c["episode"], "pnl_mean_50": c["pnl_mean_50"]} for c in r["curve"]]} for r in reps]})
    for r in out:
        b = next((x["best_J"] for x in out if x["arm"] == r["reference"]), None)
        r["J_minus_reference"] = None if b is None or r["best_J"] is None else r["best_J"] - b
    return {"arms": out, "champion": sel["champion"], "champion_form": sel["champion_form"], "select_seeds": sel["seeds"],
            "table": [{"name": n, **score(r)} for n, r in sorted(table.items(), key=lambda t: -t[1]["J"])], "cpu_hours": sum(r["cpu_hours"] for r in out),
            "curve_note": "Mean P&L of the last 50 training episodes, with exploration on. It shows learning progress and does not rank arms: "
                          "arms train in different markets and c6 has an altered reward."}


# ====================================================================== strategy explanations
def strategy_out(p, est: dict, sel_arm, sel: dict) -> dict:
    s4, inten = p.bots["s4_tuned"].cfg, est["parameters"]["intensity"]
    num = lambda **kw: [{"name": k, "value": v} for k, v in kw.items()]
    return {"observed": ["Book: three best price levels per side, 5 ms late", "Public trades: price, size and aggressor side, 5 ms late",
                         "Own orders, acknowledgements and fills", "Own cash, inventory, clock"],
            "hidden": ["The true value", "Whether a trader is informed", "Attempted orders that were not sent", "The rival's identity, position and orders", "Future prices"],
            "items": [
                {"id": "s2", "title": "Inventory-aware quotes (S2)", "formula": "r = m - q*gamma*sigma^2*tau;   quote = r ± (h + fee)",
                 "text": "Quotes sit around a reservation price r. A long position moves r down, so the ask fills sooner and the bid later.", "parameters": num(gamma=p.bots["s2_fee"].cfg.gamma)},
                {"id": "s4", "title": "Candidate scorer (S4)", "formula": "score = sum over sides of P(fill) * (edge + d*alpha - fee - L) - inventory cost",
                 "text": "For a small set of price pairs, S4 adds up expected gain times fill probability and subtracts the cost of the position. It posts the best pair, or nothing.",
                 "parameters": num(gamma=s4.gamma)},
                {"id": "s5h", "title": "Learned gate (S5H, incumbent)", "formula": "choose a only if mean_i A_i(a) - c*sd_i A_i(a) > margin, else follow S4",
                 "text": "Five networks each estimate how much better an action is than S4's action. The policy leaves S4 only when the average advantage, reduced by the disagreement, beats a margin.",
                 "parameters": num(**p.bots["s5h"].rl.gate)},
                {"id": "challenger", "title": "Challenger of Study B", "formula": f"arm {sel['champion']}, form {sel['champion_form'].split(':', 1)[1]}",
                 "text": f"The newly trained policy with the best selection score. The question behind this arm: {sel_arm.question}", "parameters": num(learner=sel_arm.learner, observation=f"version {sel_arm.obs_version}", frames=sel_arm.history)},
                {"id": "glft", "title": "Closed-form benchmark (GLFT)", "formula": "bid depth(q) = (1/k)*ln[v(q) / v(q+1)] + (1/xi)*ln(1 + xi/k) + fee",
                 "text": "Solves the finite-horizon inventory problem exactly for fills that arrive at rate A*exp(-k*depth). It shows what the textbook model earns in this venue.",
                 "parameters": num(A=inten["A"], k=inten["k"])},
                {"id": "edge", "title": "Where P&L comes from", "formula": "P&L = sum d*n*(F - price) - fees + revaluation of inventory + liquidation",
                 "text": "Every trade is split into the edge against the hidden true value F, the later change of F on the position, and the cost of closing. The parts add up to P&L exactly.",
                 "parameters": []},
                {"id": "attack", "title": "Adverse selection", "formula": "E[edge | fill] = pi_fill * E[edge | informed] + (1 - pi_fill) * E[edge | noise]",
                 "text": "Informed traders hit a quote only when it is mispriced. A policy can defend by better prices, by quoting less, or by carrying more risk; the flow page separates the three.",
                 "parameters": []}]}


# ====================================================================== overview
def study_verdict(s: dict, c: dict) -> str:
    """One answer per study; a clear gain that another clause blocks is said as such."""
    return "Yes" if s["promoted"] else "No" if c["hi"] < 0 else "Higher P&L, but not promoted" if c["lo"] > 0 else "Not shown"


def answers(rep: dict, est: dict, eco: dict, studies: list[dict]) -> list[dict]:
    out = []
    for s in studies:
        use, kind = (s["locked"], "confirmatory") if s["opened"] else (s["validation"], "validation")
        c = use["randomized"]
        verdict = study_verdict(s, c)
        fail = sum(not x["pass"] for x in use["clauses"])
        out.append({"question": s["question"], "answer": verdict, "kind": kind, "link": "/phase4/studies",
                    "text": f"{c['label']}: {interval(c)}. {len(use['clauses']) - fail} of {len(use['clauses'])} clauses passed"
                            + ("." if s["opened"] else ", so the locked seeds were not opened.")})
    e, lm = rep["flow"]["effects"].get("pi50"), est["fill"]["random"]
    if e:
        inc = e["change"]["s5h"]
        best = max(e["change"], key=lambda n: e["change"][n]["mean"])
        out.append({"question": "How much does heavy informed flow cost the incumbent?", "answer": f"{s1(inc['mean'])} ticks", "kind": "descriptive", "link": "/phase4/flow",
                    "text": f"From 0% to 50% informed attempts S5H changes by {interval(inc)}. The smallest loss is {name(best)}: {interval(e['change'][best])}."})
    hz, ec = lm["hazard"]["brier_minus_fill_model"], eco["panels"]["stress"]["s4:hazard"]["vs_reference"]
    out.append({"question": "Does a better fill model make money?", "answer": {"higher": "Yes", "lower": "No, it costs money", "inconclusive": "Not shown"}[reading(ec)],
                "kind": "exploratory", "link": "/phase4/estimators",
                "text": f"The queue-aware hazard changes the Brier score by {hz['mean']:+.5f} ({hz['lo']:+.5f} to {hz['hi']:+.5f}) on held-out episodes. Inside S4 it changes P&L by {interval(ec)}."})
    tx, et = est["toxicity"]["estimators"]["logistic"], eco["panels"]["stress"]["s4:loss_logistic"]["vs_reference"]
    out.append({"question": "Does a better toxicity score make money?", "answer": {"higher": "Yes", "lower": "No, it costs money", "inconclusive": "Not shown"}[reading(et)],
                "kind": "exploratory", "link": "/phase4/estimators",
                "text": f"The logistic model ranks losing fills with a precision-recall area of {tx['pr_area']:.2f} against a base rate of {est['toxicity']['prevalence']:.2f}. "
                        f"Inside S4 it changes P&L by {interval(et)}."})
    rk = {r["policy"]: r for r in rep["competition"]["ranking"]}
    top = {k: min(rk, key=lambda n: rk[n][f"rank_{k}"]) for k in ("mean_wealth", "points")}
    out.append({"question": "Who does best against rivals?", "answer": name(top["mean_wealth"]) if len(set(top.values())) == 1 else "Depends on the rule", "kind": "descriptive",
                "link": "/phase4/competition", "text": f"Highest average own P&L: {name(top['mean_wealth'])} ({s1(rk[top['mean_wealth']]['mean_wealth'])} ticks). Most points: "
                                                       f"{name(top['points'])} ({rk[top['points']]['points']:.1%} of matches, ties count half). The incumbent is ranked {rk['s5h']['rank_mean_wealth']} "
                                                       f"by P&L and {rk['s5h']['rank_points']} by points of {len(rk)}."})
    return out


def headline(rep: dict, studies: list[dict]) -> dict:
    win = rep["decision"]["deploy"]
    parts = []
    for s in studies:
        use = s["locked"] if s["opened"] else s["validation"]
        parts.append(f"{use['randomized']['label']}: {interval(use['randomized'])}" + ("" if s["opened"] else " on validation; locked seeds not opened"))
    if rep["decision"]["retained_incumbent"]:
        return {"severity": "warn", "title": "No challenger was promoted: S5H stays", "text": ". ".join(parts) + "."}
    return {"severity": "ok", "title": f"{name(win)} replaces S5H", "text": ". ".join(parts) + "."}


# ====================================================================== build
def _episode(tmp: Path, cfg, regime: str, who: str, bundle: Path, seed: int, want: float, out: Path) -> dict:
    ep_id, d = f"{regime}-{who}", tmp / f"{regime}-{who}"
    info = export_episode(cfg, regime, seed, None, d, bundle_path=bundle, force=True)
    if not info["replayOk"] or info["hardViolations"] or info["invariantViolations"]:
        raise RuntimeError(f"episode {ep_id} failed its checks: {info}")
    terminal = _read(d / "fills.json")["liquidation"]["terminalPnl"]
    if abs(terminal - want) > 1e-9:
        raise RuntimeError(f"episode {ep_id} does not reproduce the stored row")
    target = out / "episodes" / ep_id
    for f in ("series", "fills", "quotes"):
        _write(target / f"{f}.json", _read(d / f"{f}.json"))
    episode = {**_read(d / "episode.json"), "policy": who}
    _write(target / "episode.json", episode)
    decisions = [json.loads(x) for x in (d / "decisions.jsonl").read_text().splitlines() if x.strip()]
    for rec in decisions:
        rec["t_s"] = rec["t"] / 1e6
        rec.setdefault("rlChoice", None)
    _write(target / "decisions.json", decisions)
    _write(target / "behaviour.json", _behaviour_segments(decisions, episode["durationSec"]))
    return {"id": ep_id, "label": f"{name(who)} in {regime}", "regime": regime, "seed": seed, "policy": who, "fills": info["fills"],
            "decisions": info["decisions"], "digest": info["digest"], "terminalPnl": terminal}


def build(out: Path, p, evidence: Path, registry: Path) -> dict:
    """`p` is the loaded Phase 4 study, `evidence` the sealed results directory."""
    from .evaluation.phase4 import load_rows
    from types import SimpleNamespace
    R = {n: _read(evidence / f"{n}.json") for n in ("report", "select", "training", "estimators", "economic", "pilot", "validate_a", "validate_b", "lock",
                                                    "timing", "manifest")}
    rep, sel, lk = R["report"], R["select"], R["lock"]
    vals = {"a": R["validate_a"], "b": R["validate_b"]}
    rows = {t: load_rows(evidence / t / "episodes.csv.gz") for t in ("validate_a", "validate_b")}
    rows.update({t: load_rows(evidence / "evaluate" / f"{t}.csv.gz") for t in ("locked", "locked_b") if (evidence / "evaluate" / f"{t}.csv.gz").is_file()})
    studies = [study_block(k, rep, vals[k], lk["gate"]) for k in "ab"]
    champ, arms = sel["champion"], {a: SimpleNamespace(**v) for a, v in sel["settings"].items()}
    labels = {n: {"label": a, "description": b, "kind": KIND[n]} for n, (a, b) in NAMES.items()}
    labels[CAND] = {"label": "Challenger", "kind": "learned", "description": f"Best newly trained policy: arm {champ}, form {sel['champion_form'].split(':', 1)[1]}."}
    files = {
        "overview": {"headline": headline(rep, studies), "decision": rep["decision"], "answers": answers(rep, R["estimators"], R["economic"], studies),
                     "episodes": rep["episodes"], "sample": {"pilot_sd": R["pilot"]["sd_paired"], "N": R["pilot"]["N"], "half_width": R["pilot"]["expected_half_width"],
                                                             "note": R["pilot"]["power_note"]},
                     "units": "ticks of liquidated P&L per 150-second episode (1 tick = 0.01 currency per lot)"},
        "studies": {"regimes": list(TUNE_REGIMES), "studies": studies,
                    "score_formula": "J = mean P&L - 0.5 x max(0, -worst 5% mean) - 2 x RMS inventory^2 - 0.01 x fills"},
        "risk": risk_block(rep, rows, vals), "flow": flow_out(rep), "competition": competition_out(rep),
        "estimators": estimators_out(R["estimators"], R["economic"]), "training": training_out(R["training"], sel, arms),
        "strategy": strategy_out(p, R["estimators"], arms[champ], sel),
        "provenance": {"lock": lk, "manifest": {k: v for k, v in R["manifest"].items() if k != "config"}, "timing": R["timing"],
                       "splits": [{"name": k, "range": v, "class": SPLIT_CLASS[k],
                                   "state": "opened once" if k in lk["opens"] else "never opened" if k in lk["stays_closed"] else "used before the lock"}
                                  for k, v in p.raw["seeds"].items()],
                       "spent": [json.loads(x) for x in registry.read_text().splitlines() if x] if registry.is_file() else [],
                       "sealed_files": len((evidence / "SHA256SUMS").read_text().splitlines())}}
    for n, body in files.items():
        _write(out / f"{n}.json", body)
    seed = p.seeds("validate_b")[0]
    want = {(r["policy"], r["regime"]): r["pnl"] for r in rows["validate_b"] if r["seed"] == seed and r["panel"] == "validate_b_nom"}
    from .evaluation.p4_config import ROOT
    bundles = {CAND: evidence / "bundles" / f"{champ}.json", "s5h": ROOT / p.raw["bundles"]["s5h"]}
    with tempfile.TemporaryDirectory() as tmp:
        eps = [_episode(Path(tmp), p.cfg, g, n, b, seed, want[n, g], out) for g in EPISODE_REGIMES for n, b in bundles.items()]
    _write(out / "index.json", {
        "schema_version": SCHEMA_VERSION, "phase": 4, "files": [f"{n}.json" for n in files], "labels": labels, "behaviour_labels": BEHAVIOURS, "episodes": eps,
        "episode_note": f"First seed of the second validation split ({seed}) in two regimes fixed in advance; not chosen for the result. Same market for both policies.",
        "source": {"git_sha": lk["git_sha"], "git_dirty": lk["git_dirty"], "code_hash": lk["code_hash"], "config_hash": lk["config_hash"]}, "synthetic": True})
    return {"out": str(out), "files": len(files) + 1, "episodes": len(eps)}
