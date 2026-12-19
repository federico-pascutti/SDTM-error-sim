SEED ?= 20261218

.PHONY: raw test

raw:
	uv run python -m sdtm_error_sim.generate_raw --seed $(SEED)

test:
	uv run pytest -q
