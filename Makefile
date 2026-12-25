SEED ?= 20261218

.PHONY: raw reference sdtm clean-sdtm core test

raw:
	uv run python -m sdtm_error_sim.generate_raw --seed $(SEED)

# Downloads the NCI EVS SDTM CT file (the only network step) and checks its SHA-256 against reference/ct_version.txt.
reference:
	uv run python -m sdtm_error_sim.reference

sdtm: raw
	uv run python -m sdtm_error_sim.sdtm.run --raw data/raw/clean --randomization data/raw/randomization_list.csv --out output/clean

clean-sdtm:
	rm -rf output/clean

# Runs CDISC CORE (tools/core/core/, not committed) on the XPT files. It must run from its own folder, with absolute paths.
core: sdtm
	mkdir -p output/core
	cd tools/core/core && ./core validate -s sdtmig -v 3-4 -ct sdtmct-2026-09-25 \
		-d "$(CURDIR)/output/clean" -ft xpt -of json -o "$(CURDIR)/output/core/clean" -p disabled

test:
	uv run pytest -q
