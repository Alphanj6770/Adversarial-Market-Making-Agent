# Targets: run (offline demo), verify (tests + demo), research (Phase 2 fit + locked evaluation),
# regression (Phase 1 parameters on the retired Phase 1 seeds), tournament-mock BUNDLE=<path>,
# bench, docker-smoke.
UV ?= uv
RUN = PYTHONPATH=src $(UV) run --frozen python -m aegismm

.PHONY: run verify research regression tournament-mock bench docker-smoke frontend-data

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
