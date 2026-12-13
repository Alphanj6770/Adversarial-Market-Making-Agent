# Phase 4 reference repositories

Each repository was cloned and read. Nothing from any of them was executed, and no code was copied. Results quoted in their READMEs are the authors' claims. For the seven that could be cloned, the revision reviewed is the one pinned in [PHASE_4_PLAN.md](design-history/PHASE_4_PLAN.md) and was still the current HEAD on 12 December 2026.

| Repository | Revision | License | Decision |
|---|---|---|---|
| [thewilliamliu/orderbook](https://github.com/thewilliamliu/orderbook) | `8d3d6ab` | MIT | Adapted |
| [joaquinbejar/market-maker-rs](https://github.com/joaquinbejar/market-maker-rs) | `a1458b2` | MIT | Adapted |
| [JJJerome/mbt_gym](https://github.com/JJJerome/mbt_gym) | `1e1aa38` | BSD-3 | Test ideas adopted |
| [leandro-sbetancourt/gym-mm-pooled-competition](https://github.com/leandro-sbetancourt/gym-mm-pooled-competition) | `c8557b6` | BSD-3 | Idea adapted, fill rule rejected |
| [Ranjan-V/RL-Market-Maker](https://github.com/Ranjan-V/RL-Market-Maker) | `dcca0df` | MIT | Objective rejected |
| [octavi42/prediction-market-maker](https://github.com/octavi42/prediction-market-maker) | `3ae051b` | MIT | One idea adapted |
| [Leotaby/Market-Making-Simulator](https://github.com/Leotaby/Market-Making-Simulator) | `a6acdc2` | MIT | Plot style adopted |
| [deuavt/order-book-simulator](https://github.com/deuavt/order-book-simulator) | none | unknown | Not accessible, nothing claimed |

## What each one contributed

**thewilliamliu/orderbook.** Splits a maker's profit by who traded against it, and widens quotes by a multiple of recent signed flow.
- Adapted: counterparty attribution ([attribution.py](../src/aegismm/evaluation/attribution.py)), a toxicity sweep with a fixed arrival clock ([flow_sweep.py](../src/aegismm/evaluation/flow_sweep.py)), and flow widening as one tested variant of S4.
- Rejected: its informed trader acts on a future value, and it marks final positions at the true value. Ours trades on a noisy current signal, and we liquidate against the book.

**joaquinbejar/market-maker-rs.** A Rust library with finite and asymptotic GLFT solutions.
- Adapted: the bounded-inventory control, re-derived with a fee and solved independently ([glft.py](../src/aegismm/quant/glft.py)).
- Rejected: its intensity fit regresses the log of fill times on distance and leaves out unfilled exposure (audit item B2). The move to Rust was rejected earlier, after profiling.

**JJJerome/mbt_gym.** Separates arrival, price, fill and reward models.
- Adopted: testing each component against a closed form.
- Deferred: its vectorized model steps have no queue and no private reports. Our learner trains on the real event-driven exchange.

**gym-mm-pooled-competition.** Models rivals as one pooled inventory that shifts competing depth.
- Adapted: the question of how sensitive a policy is to competing depth. We answer it with real frozen bots on one exchange, and with public depth signals ([competition.py](../src/aegismm/agent/competition.py)).
- Rejected: the fill rule `exp(−k·max(0, δ − tick − δ_comp))` replaces price-time priority, so a strategy tuned to it need not work in a queue.

**Ranjan-V/RL-Market-Maker.** PPO and SAC scripts for a crypto pair.
- Rejected: the documented reward leaves out the change in inventory value, so it is not marked wealth. Both training scripts import a module, `env.market_env`, that is not in the repository, so the results cannot be reproduced from it.
- Kept as a test: our raw rewards add up to the final score exactly, in integers.

**octavi42/prediction-market-maker.** A strategy for a binary prediction market. The author reports second place.
- Adapted: watching how quickly displayed size is replenished, rebuilt from public depth only.
- Rejected: its code reads the rival's prices directly, settles at 0 or 1, and cancels everything on each step. None of that carries over to this exchange.

**Leotaby/Market-Making-Simulator.** A teaching project with tabular Q-learning.
- Adopted: small response-surface plots.
- Rejected: a lookup table as a deployed policy. It cannot see queue position, and the assignment excludes it.

**deuavt/order-book-simulator.** `git clone` fails with "repository not found". Nothing is claimed about it. Our exchange is checked against our own independent reference matcher instead.

## Papers

Guéant, Lehalle and Fernandez-Tapia ([1105.3115](https://arxiv.org/abs/1105.3115)), Jerome et al. ([2209.07823](https://arxiv.org/abs/2209.07823)), Dabney et al. ([1710.10044](https://arxiv.org/abs/1710.10044)), Schulman et al. ([1707.06347](https://arxiv.org/abs/1707.06347)), Haarnoja et al. ([1801.01290](https://arxiv.org/abs/1801.01290)), Christodoulou ([1910.07207](https://arxiv.org/abs/1910.07207)), Avellaneda and Stoikov (2008), Glosten and Milgrom (1985), Rockafellar and Uryasev (2000), Ng, Harada and Russell (1999), Aalen and Johansen (1978).
