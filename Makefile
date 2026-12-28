MAIN_SEED = 20261218
SEED ?= $(MAIN_SEED)
# The main seed writes to data/raw/ and output/. Any other seed writes only to output/seed-<n>/, so it never replaces the main results.
ifeq ($(SEED),$(MAIN_SEED))
RAW = data/raw
OUT = output
else
RAW = output/seed-$(SEED)/raw
OUT = output/seed-$(SEED)
endif
# The seeds of `make sweep`, fixed before its first run.
SWEEP_SEEDS = 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20

.PHONY: raw reference sdtm clean-sdtm core queries listings test all clean-run seeded-raw seeded-queries seeded-sdtm core-seeded seeded-listings score results sweep clean-sweep robustness

raw:
	uv run python -m sdtm_error_sim.generate_raw --seed $(SEED) --out $(RAW)

# Downloads the NCI EVS SDTM CT file (the only network step) and checks its SHA-256 against reference/ct_version.txt.
reference:
	uv run python -m sdtm_error_sim.reference

sdtm: raw
	uv run python -m sdtm_error_sim.sdtm.run --raw $(RAW)/clean --randomization $(RAW)/randomization_list.csv --out $(OUT)/clean

clean-sdtm:
	rm -rf $(OUT)/clean

# Runs CDISC CORE (tools/core/core/, not committed) on the XPT files. It must run from its own folder, with absolute paths.
core: sdtm
	mkdir -p $(OUT)/core
	cd tools/core/core && ./core validate -s sdtmig -v 3-4 -ct sdtmct-2026-09-25 \
		-d "$(CURDIR)/$(OUT)/clean" -ft xpt -of json -o "$(CURDIR)/$(OUT)/core/clean" -p disabled

# Runs the edit checks of study/dvp.yaml, then the site answers the queries. Logs and corrected data go to output/queries/.
queries: raw
	uv run python -m sdtm_error_sim.edit_checks --raw $(RAW)/clean --out $(OUT)/queries/clean
	uv run python -m sdtm_error_sim.site_responses --raw $(RAW)/clean --source $(RAW)/clean --queries $(OUT)/queries/clean

# Writes the review listings of study/dvp.yaml (RL rules) from the SDTM datasets.
listings: sdtm
	uv run python -m sdtm_error_sim.review_listings --sdtm $(OUT)/clean --out $(OUT)/listings/clean

# ---------------------------------------------------------------- experiment: the seeded study
# From scratch: clean study, seeded study, CORE on both, listings, score and result pages. CORE takes about 5 minutes per study.
# The result pages describe the main seed, so another seed leaves them alone.
all:
	$(MAKE) clean-run
	$(MAKE) core
	$(MAKE) core-seeded
	$(MAKE) seeded-listings
	$(MAKE) score
ifeq ($(SEED),$(MAIN_SEED))
	$(MAKE) results
endif

# Removes what `all` writes. The CORE reports of earlier rounds (output/core/clean_round*.json) and the sweep results stay.
clean-run:
	rm -rf $(RAW) $(OUT)/clean $(OUT)/seeded $(OUT)/queries/seeded $(OUT)/listings/seeded
	rm -f $(OUT)/core/clean.json $(OUT)/core/seeded.json
	rm -f $(OUT)/results/detection_matrix.csv $(OUT)/results/false_positives.csv $(OUT)/results/summary.csv

seeded-raw: raw
	uv run python -m sdtm_error_sim.inject --stage raw --clean $(RAW)/clean --randomization $(RAW)/randomization_list.csv --seeded $(RAW)/seeded --sdtm $(OUT)/seeded

seeded-queries: seeded-raw
	uv run python -m sdtm_error_sim.edit_checks --raw $(RAW)/seeded --out $(OUT)/queries/seeded
	uv run python -m sdtm_error_sim.site_responses --raw $(RAW)/seeded --source $(RAW)/clean --queries $(OUT)/queries/seeded

seeded-sdtm: seeded-queries
	uv run python -m sdtm_error_sim.sdtm.run --raw $(OUT)/queries/seeded/post_query_raw --randomization $(RAW)/randomization_list.csv --out $(OUT)/seeded
	uv run python -m sdtm_error_sim.inject --stage sdtm --clean $(RAW)/clean --randomization $(RAW)/randomization_list.csv --post-query $(OUT)/queries/seeded/post_query_raw --sdtm $(OUT)/seeded

core-seeded: seeded-sdtm
	mkdir -p $(OUT)/core
	cd tools/core/core && ./core validate -s sdtmig -v 3-4 -ct sdtmct-2026-09-25 \
		-d "$(CURDIR)/$(OUT)/seeded" -ft xpt -of json -o "$(CURDIR)/$(OUT)/core/seeded" -p disabled

# These two use the files that are there; `make all` rebuilds everything first.
seeded-listings:
	uv run python -m sdtm_error_sim.review_listings --sdtm $(OUT)/seeded --out $(OUT)/listings/seeded

score:
	uv run python -m sdtm_error_sim.score --output $(OUT) --out $(OUT)/results

# Fills the tables of docs/results.md and README.md from output/results/.
results:
	uv run python -m sdtm_error_sim.report results

# ---------------------------------------------------------------- robustness: the experiment with other seeds
# About 10 minutes per seed. If it stops, run it again: finished seeds are skipped. After a code change, run clean-sweep first.
sweep:
	uv run python -m sdtm_error_sim.sweep --seeds $(SWEEP_SEEDS)

clean-sweep:
	rm -rf output/sweep

# Fills the tables of docs/robustness.md from the sweep results.
robustness:
	uv run python -m sdtm_error_sim.report robustness

test:
	uv run pytest -q
