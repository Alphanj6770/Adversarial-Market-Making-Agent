# Targets: run (offline demo), verify (tests + demo), research (held-out benchmark),
# tournament-mock (paired head-to-head rehearsal), bench (runtime evidence).
UV ?= uv
RUN = PYTHONPATH=src $(UV) run --frozen python -m aegismm

.PHONY: run verify research tournament-mock bench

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

tournament-mock:
	$(UV) sync --frozen
	$(RUN) --config configs/tournament-mock.toml match --tuned $$(ls -td runs/research-*/ 2>/dev/null | head -1)summary.json

bench:
	$(UV) sync --frozen
	$(RUN) bench
