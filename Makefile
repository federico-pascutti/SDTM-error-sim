SEED ?= 20261218

.PHONY: raw reference sdtm clean-sdtm test

raw:
	uv run python -m sdtm_error_sim.generate_raw --seed $(SEED)

# Downloads the NCI EVS SDTM CT file (the only network step) and checks its SHA-256 against reference/ct_version.txt.
reference:
	uv run python -m sdtm_error_sim.reference

sdtm: raw
	uv run python -m sdtm_error_sim.sdtm.run --raw data/raw/clean --randomization data/raw/randomization_list.csv --out output/clean

clean-sdtm:
	rm -rf output/clean

test:
	uv run pytest -q
