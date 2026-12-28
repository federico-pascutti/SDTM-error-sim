SEED ?= 20261218

.PHONY: raw reference sdtm clean-sdtm core queries listings test all clean-run seeded-raw seeded-queries seeded-sdtm core-seeded seeded-listings score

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

# Runs the edit checks of study/dvp.yaml, then the site answers the queries. Logs and corrected data go to output/queries/.
queries: raw
	uv run python -m sdtm_error_sim.edit_checks --raw data/raw/clean --out output/queries/clean
	uv run python -m sdtm_error_sim.site_responses --raw data/raw/clean --source data/raw/clean --queries output/queries/clean

# Writes the review listings of study/dvp.yaml (RL rules) from the SDTM datasets.
listings: sdtm
	uv run python -m sdtm_error_sim.review_listings --sdtm output/clean --out output/listings/clean

# ---------------------------------------------------------------- experiment: the seeded study
# From scratch: clean study, seeded study, CORE on both, listings and score. CORE takes about 5 minutes per study.
all:
	$(MAKE) clean-run
	$(MAKE) core
	$(MAKE) core-seeded
	$(MAKE) seeded-listings
	$(MAKE) score

# Removes what `all` writes. The CORE reports of earlier rounds (output/core/clean_round*.json) stay.
clean-run:
	rm -rf data/raw output/clean output/seeded output/queries/seeded output/listings/seeded output/results
	rm -f output/core/clean.json output/core/seeded.json

seeded-raw: raw
	uv run python -m sdtm_error_sim.inject --stage raw

seeded-queries: seeded-raw
	uv run python -m sdtm_error_sim.edit_checks --raw data/raw/seeded --out output/queries/seeded
	uv run python -m sdtm_error_sim.site_responses --raw data/raw/seeded --source data/raw/clean --queries output/queries/seeded

seeded-sdtm: seeded-queries
	uv run python -m sdtm_error_sim.sdtm.run --raw output/queries/seeded/post_query_raw --randomization data/raw/randomization_list.csv --out output/seeded
	uv run python -m sdtm_error_sim.inject --stage sdtm

core-seeded: seeded-sdtm
	mkdir -p output/core
	cd tools/core/core && ./core validate -s sdtmig -v 3-4 -ct sdtmct-2026-09-25 \
		-d "$(CURDIR)/output/seeded" -ft xpt -of json -o "$(CURDIR)/output/core/seeded" -p disabled

# These two use the files that are there; `make all` rebuilds everything first.
seeded-listings:
	uv run python -m sdtm_error_sim.review_listings --sdtm output/seeded --out output/listings/seeded

score:
	uv run python -m sdtm_error_sim.score

test:
	uv run pytest -q
