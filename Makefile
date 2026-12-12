# Targets: run (offline demo), verify (tests + demo), research (Phase 2 fit + locked evaluation),
# regression (Phase 1 parameters on the retired Phase 1 seeds), tournament-mock BUNDLE=<path>,
# bench, docker-smoke. Phase 3 (installs the optional torch group on demand): rl-smoke, rl-train, rl-evaluate,
# rl-match, phase3. docker-rl-smoke plays the trained bundle in the torch-free image.
UV ?= uv
RUN = PYTHONPATH=src $(UV) run --frozen python -m aegismm

.PHONY: run verify research regression tournament-mock bench docker-smoke frontend-data
.PHONY: rl-smoke rl-train rl-evaluate rl-match phase3 docker-rl-smoke

run:
	$(UV) sync --frozen
	$(RUN) demo

verify:
	$(UV) sync --frozen
	PYTHONPATH=src $(UV) run --frozen pytest
	$(RUN) demo

research:
	$(UV) sync --frozen
	$(RUN) research

regression:
	$(UV) sync --frozen
	$(RUN) regression

# explicit artifact only: no wildcard and no "latest run"
tournament-mock:
	@test -n "$(BUNDLE)" || { echo "usage: make tournament-mock BUNDLE=runs/<run>/fit/model_manifest.json" >&2; exit 2; }
	$(UV) sync --frozen
	$(RUN) --config configs/tournament-mock.toml match --bundle $(BUNDLE)

bench:
	$(UV) sync --frozen
	$(RUN) bench

# Needs a running Docker daemon (network only for the first base-image pull). Builds from the digest pinned in
# the Dockerfile with no layer cache, then runs the demo with NO network; the replay digest must verify.
docker-smoke:
	time docker build --no-cache -t aegismm:smoke .
	time docker run --rm --network none aegismm:smoke demo


# Precomputed JSON for the frontend (frontend/public/data/); field reference in docs/FRONTEND_DATA.md
frontend-data:
	$(UV) sync --frozen
	$(RUN) frontend-data

# ---------------------------------------------------------------- Phase 3
# OUT is the run directory. Stages refuse to overwrite earlier output; evaluate and match refuse to run if the
# configuration, the code or a bundle changed after the lock.
CONFIG ?= configs/research-phase3.toml
OUT ?= runs/p3
RLPY = PYTHONPATH=src $(UV) run --frozen --group rl python -m aegismm
RL = $(RLPY) --config $(CONFIG) rl
SMOKE_OUT ?= runs/rl-smoke-$(shell date +%Y%m%d-%H%M%S)

# every stage on debug seeds with tiny budgets: correctness only, its numbers are not evidence
rl-smoke:
	$(RLPY) --config configs/rl-smoke.toml rl all --run $(SMOKE_OUT)

# train and validation seeds only
rl-train:
	$(RL) prepare --run $(OUT)
	$(RL) controls --run $(OUT)
	$(RL) pilot --run $(OUT)
	$(RL) train --run $(OUT)
	$(RL) select --run $(OUT)

# freezes everything, then opens the test and stress seeds ONCE
rl-evaluate:
	$(RL) lock --run $(OUT)
	$(RL) evaluate --run $(OUT)

rl-match:
	$(RL) match --run $(OUT)

phase3:
	$(RL) all --run $(OUT)

# trained policy, torch-free image, no network, bundle mounted read-only
docker-rl-smoke: BUNDLE = results/phase3/selected_bundle.json
docker-rl-smoke:
	docker build -t aegismm:smoke .
	docker run --rm --network none -v "$(CURDIR)/$(BUNDLE):/bundle.json:ro" aegismm:smoke --config /app/configs/tournament-mock.toml --out /tmp/runs match --bundle /bundle.json
