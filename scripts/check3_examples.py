"""Worked examples for CHECK3_RESULTS.md, on reserved debug seeds only: one fill of a kept order, one cancel race, one losing replay.

    PYTHONPATH=src python scripts/check3_examples.py"""
from aegismm.agent.check3 import RuleSpec
from aegismm.agent.orders import CANCEL_PENDING
from aegismm.domain import CancelAck, CancelOrder, FillReport
from aegismm.evaluation import attribution as att, check3_trace as tr
from aegismm.evaluation.check3_policies import load_setup
from aegismm.evaluation.p4_config import ROOT
from aegismm.evaluation.runner import BOT_OWNER0, EpisodeSession


def watched(setup, regime, seed, names):
    trace = att.VenueTrace()
    s = EpisodeSession(setup.cfg, regime, seed, [setup.bots[n] for n in names], sink=trace)
    return s, trace


def kept_fill(setup, regime="queue_pressure", seed=810001):
    s, trace = watched(setup, regime, seed, ("retain_v1", "tight"))
    w = tr._Watch(s.live[0][0].engine)
    s.k.run(s.T)
    r = s.finalize()
    fills = {f["cid"]: f for f in att.fill_rows(s, BOT_OWNER0, trace)}
    c = next(c for c in w.changes if c["real"] and c["cid"] in fills)
    print(f"KEPT ORDER, {regime}, seed {seed}, digest {r.digest[:16]}")
    for k, v in c.items():
        print(f"  {k}: {v}")
    print("  fill:", fills[c["cid"]])


def cancel_race(setup, seeds, regime="queue_pressure"):
    for seed in seeds:
        s, _ = watched(setup, regime, seed, ("retain_v1", "tight"))
        e = s.live[0][0].engine
        sent, log, on_event, finish = {}, [], e.on_event, e.finish

        def acts(p, q):
            a = finish(p, q)
            sent.update({x.cid: p.now for x in a if isinstance(x, CancelOrder)})
            return a

        def event(ev, now):
            o = e.orders.orders.get(getattr(ev, "cid", None))
            if o is not None and o.state == CANCEL_PENDING and isinstance(ev, FillReport):
                log.append({"cid": ev.cid, "side": ev.side, "price": ev.price, "cancel_sent_us": sent[ev.cid], "venue_fill_us": ev.ts, "fill_report_us": now,
                            "inventory_before": e.ledger.inventory, "exposure_before": e.orders.exposure()})
            on_event(ev, now)
            if log and "inventory_after" not in log[-1] and isinstance(ev, FillReport):
                log[-1] |= {"inventory_after": e.ledger.inventory, "exposure_after": e.orders.exposure()}
            if log and isinstance(ev, CancelAck) and ev.cid == log[-1]["cid"]:
                log[-1] |= {"cancel_answer_us": now, "cancel_ok": ev.ok, "venue_filled": ev.cum_filled}
        e.on_event, e.finish = event, acts
        s.k.run(s.T)
        s.finalize()
        if log:
            print(f"\nCANCEL RACE, {regime}, seed {seed}: {len(log)} in this episode")
            for k, v in log[0].items():
                print(f"  {k}: {v}")
            return


def losing_replay(setup, regime, seeds):
    rule = RuleSpec(**setup.manifests["retain_v1"]["rule"])
    got = [tr.paired_replay(setup.cfg, setup.bots["s4_tuned"], rule, setup.bots["tight"], regime, s, i) for s in seeds for i in (0, 1)]
    print(f"\nWORST ONE-CHANGE REPLAY of {len(got)} in {regime}")
    for k, v in min((g for g in got if g["changed"]), key=lambda g: g["own"]).items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    x = load_setup(ROOT / "configs/research-check3.toml")
    kept_fill(x)
    cancel_race(x, range(810001, 810006))
    losing_replay(x, "thin", range(810011, 810014))
