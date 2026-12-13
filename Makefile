# Targets: run (the submitted agent S5H on sample inputs), docker-run (the same in a container), verify (tests + demos), research (Phase 2 fit + locked evaluation),
# regression (Phase 1 parameters on the retired Phase 1 seeds), tournament-mock BUNDLE=<path>,
# bench, docker-smoke. Phase 3 (installs the optional torch group on demand): rl-smoke, rl-train, rl-evaluate,
# rl-match, phase3. docker-rl-smoke plays the trained bundle in the torch-free image.
# Phase 4: p4-smoke and p4-reproduce are quick checks; the other p4-* targets are the opt-in study (hours).
UV ?= uv
RUFF = $(UV)x ruff@0.17.7
RUN = PYTHONPATH=src $(UV) run --frozen python -m aegismm

.PHONY: run docker-run verify research regression tournament-mock bench docker-smoke frontend-data lint stress stress-quick objective-report
.PHONY: rl-smoke rl-train rl-evaluate rl-match phase3 docker-rl-smoke
.PHONY: p4-smoke p4-prepare p4-train p4-select p4-estimators p4-economic p4-pilot p4-validate p4-lock p4-evaluate p4-match p4-timing p4-report p4-reproduce p4-profile

run:
	$(UV) sync --frozen
	$(RUN) demo

# Docker only, no uv needed: builds the image (network for the base image and uv), then runs offline. Output lands in runs/.
docker-run:
	docker build -t aegismm:local .
	mkdir -p runs
	docker run --rm --network none --user "$$(id -u):$$(id -g)" -v "$(CURDIR)/runs:/app/runs" aegismm:local

verify:
	$(UV) sync --frozen
	$(RUFF) check src tests scripts
	PYTHONPATH=src $(UV) run --frozen pytest
	$(RUN) demo
	$(RUN) baseline-demo

research:
	$(UV) sync --frozen
	$(RUN) research

# static correctness checks (ruff 0.17.7, exact pin): undefined names, unused imports and variables
lint:
	$(RUFF) check src tests scripts

# S5H with and without the session guard in six stress regimes, 30 seeds (~75 s on 4 cores); safety-gated, P&L reported
stress:
	$(UV) sync --frozen
	$(RUN) stress

# the same on 3 seeds: a CI smoke, not evidence
stress-quick:
	$(UV) sync --frozen
	$(RUN) stress --seeds 3

# which frozen policy each possible score would prefer, from stored episodes (~10 s, retrospective, changes nothing). Another score:
# make objective-report PRICES="--price inventory=10 --price tail=1"
objective-report:
	$(UV) sync --frozen
	$(RUN) objectives $(PRICES)

regression:
	$(UV) sync --frozen
	$(RUN) regression

# explicit artifact only: no wildcard and no "latest run"
tournament-mock:
	@test -n "$(BUNDLE)" || { echo "usage: make tournament-mock BUNDLE=runs/<run>/fit/model_manifest.json" >&2; exit 2; }
	$(UV) sync --frozen
	$(RUN) --config configs/tournament-mock.toml match --bundle "$(BUNDLE)"

# the submitted agent; `python -m aegismm bench --policy s3` measures a built-in rule
bench:
	$(UV) sync --frozen
	$(RUN) bench --bundle results/phase3/selected_bundle.json

# Needs a running Docker daemon (network only for the first base-image pull). Builds from the digest pinned in
# the Dockerfile with no layer cache, then runs the default command (the demo of S5H, packaged in the image) with NO network.
docker-smoke:
	time docker build --no-cache -t aegismm:smoke .
	time docker run --rm --network none aegismm:smoke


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

# ---------------------------------------------------------------- Phase 4
# Stages run in this order and refuse to overwrite earlier output. P4_OUT is the run directory. The locked seeds open once:
# results/phase4/spent_seeds.jsonl records it, so a second study needs a new seed range in configs/research-phase4.toml.
# Only p4-prepare, p4-train and p4-select need the optional torch group.
P4_OUT ?= runs/p4/main
P4 = $(RUN) p4

# the whole locked workflow on debug seeds in a temporary directory: correctness only, its numbers are not evidence
p4-smoke:
	$(UV) sync --frozen
	$(P4) smoke

p4-prepare p4-train p4-select: p4-%:
	$(RLPY) p4 $* --run $(P4_OUT)

p4-estimators p4-economic p4-pilot p4-validate p4-lock p4-evaluate p4-match p4-timing p4-report: p4-%:
	$(UV) sync --frozen
	$(P4) $* --run $(P4_OUT)

# from a clean checkout: file hashes, every published statistic from the stored rows, and a replay of stored episodes
p4-reproduce:
	$(UV) sync --frozen
	$(P4) reproduce

# where training time goes; run it on an otherwise idle machine
p4-profile:
	$(RLPY) p4 profile --run $(P4_OUT)
