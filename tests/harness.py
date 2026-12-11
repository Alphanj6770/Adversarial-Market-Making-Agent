"""Small helpers for tests that need a real exchange, transport and engine."""
from aegismm.adapters.local import LocalBot
from aegismm.agent.engine import AgentEngine
from aegismm.agent.policies import make_policy
from aegismm.config import AgentCfg, LatencyCfg
from aegismm.domain import BookUpdate, Instrument
from aegismm.sim.exchange import Exchange
from aegismm.sim.kernel import Kernel, Recorder, RngStreams

INST = Instrument()


def book(ts, seq, bid=1000, ask=1003, bsz=5, asz=5):
    return BookUpdate(ts, seq, ((bid, bsz),), ((ask, asz),))


def engine(policy="s0", inst=INST, t_end=10**12, **kw):
    cfg = AgentCfg(policy=policy, **kw)
    return AgentEngine(cfg, inst, make_policy(policy), seed=1, t_end_us=t_end)


def world(lat=None, policy="s0", T=60_000_000, inst=INST, **agent_kw):
    """Kernel + exchange + one subscribed engine. The caller drives the exchange directly."""
    lat = lat or LatencyCfg()
    k = Kernel()
    streams = RngStreams(1)
    ex = Exchange(k, inst, streams, lat, Recorder(), {})
    eng = engine(policy, inst, T, **agent_kw)
    bot = LocalBot("b", 100, eng, ex, k, lat, streams.get("bot"), 2, None, T)
    return k, ex, eng, bot
