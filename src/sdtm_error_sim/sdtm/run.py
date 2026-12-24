"""Map one raw study folder to SDTM: python -m sdtm_error_sim.sdtm.run --raw data/raw/clean --out output/clean.

The mapping has no random step, so it takes no seed: the raw data already carry it.
"""

import argparse
import csv
from pathlib import Path

from sdtm_error_sim.sdtm import spec
from sdtm_error_sim.sdtm.ae import DICTIONARY, load_dictionary, map_ae
from sdtm_error_sim.sdtm.cm import map_cm
from sdtm_error_sim.sdtm.common import Row, load
from sdtm_error_sim.sdtm.da import map_da
from sdtm_error_sim.sdtm.dm import map_dm
from sdtm_error_sim.sdtm.ds import map_ds
from sdtm_error_sim.sdtm.ex import map_ex
from sdtm_error_sim.sdtm.ie import map_ie
from sdtm_error_sim.sdtm.mh import map_mh
from sdtm_error_sim.sdtm.qs import map_qs
from sdtm_error_sim.sdtm.ts import map_ts
from sdtm_error_sim.sdtm.vs import map_vs


def map_study(raw_dir: Path, randomization_csv: Path, dictionary: Path = DICTIONARY) -> tuple[dict[str, list[Row]], list[Row]]:
    study = load(raw_dir, randomization_csv)
    dm = map_dm(study)
    ae, uncoded = map_ae(study, load_dictionary(dictionary))
    domains = {
        "DM": dm, "IE": map_ie(study), "MH": map_mh(study), "AE": ae, "CM": map_cm(study), "EX": map_ex(study),
        "DA": map_da(study), "VS": map_vs(study), "QS": map_qs(study), "DS": map_ds(study), "TS": map_ts(dm),
    }
    return domains, uncoded


def write_study(raw_dir: Path, randomization_csv: Path, out: Path, dictionary: Path = DICTIONARY) -> None:
    from sdtm_error_sim.sdtm.write import write_domain

    domains, uncoded = map_study(raw_dir, randomization_csv, dictionary)
    out.mkdir(parents=True, exist_ok=True)
    metadata = spec.load()
    for name, rows in domains.items():
        write_domain(metadata[name], rows, out)
    with (out / "uncoded_terms.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["USUBJID", "AESPID", "AETERM"], lineterminator="\n")
        writer.writeheader()
        writer.writerows(uncoded)


def main() -> None:
    parser = argparse.ArgumentParser(description="Map raw EDC data to SDTM (XPT v5 and Dataset-JSON).")
    parser.add_argument("--raw", type=Path, default=Path("data/raw/clean"))
    parser.add_argument("--randomization", type=Path, default=Path("data/raw/randomization_list.csv"))
    parser.add_argument("--out", type=Path, default=Path("output/clean"))
    parser.add_argument("--dictionary", type=Path, default=DICTIONARY)
    args = parser.parse_args()
    write_study(args.raw, args.randomization, args.out, args.dictionary)


if __name__ == "__main__":
    main()
