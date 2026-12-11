# Targets: run (offline demo), verify (tests + demo), research (Phase 2 fit + locked evaluation),
# regression (Phase 1 parameters on the retired Phase 1 seeds), tournament-mock BUNDLE=<path>,
# bench, docker-smoke.
UV ?= uv
RUN = PYTHONPATH=src $(UV) run --frozen python -m aegismm

.PHONY: run verify research regression tournament-mock bench docker-smoke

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

# Needs a running Docker daemon and network. Resolves the base digest, builds, runs the demo with NO network.
docker-smoke:
	@BASE=$$(docker buildx imagetools inspect python:3.12-slim --format '{{.Manifest.Digest}}' 2>/dev/null); \
	  test -n "$$BASE" || { echo "could not resolve a base digest (network/daemon needed)" >&2; exit 2; }; \
	  echo "base image digest: $$BASE"; \
	  time docker build --build-arg BASE_IMAGE=python:3.12-slim@$$BASE -t aegismm:smoke . && \
	  time docker run --rm --network none aegismm:smoke demo
