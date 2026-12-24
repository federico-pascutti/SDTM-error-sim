"""Download the NCI EVS SDTM Controlled Terminology file and check its SHA-256.

The file is not committed (reference/ is ignored). Its date, URL and SHA-256 are committed in
reference/ct_version.txt. On the first run, when that file does not exist yet, it is written and must be reviewed
and committed; on every later run a different SHA-256 stops with an error.
This is the only module that uses the network.
"""

import argparse
import hashlib
import sys
import urllib.request
from pathlib import Path

CT_DATE = "2026-09-25"
CT_URL = "https://evs.nci.nih.gov/ftp1/CDISC/SDTM/Archive/SDTM/SDTM%20Terminology%202026-09-25.txt"
CT_FILE = f"sdtm_ct_{CT_DATE}.txt"
CT_SIZE = 13848826  # bytes of the 2026-09-25 text file
CT_HEADER = "Code\tCodelist Code\tCodelist Extensible (Yes/No)"


def looks_like_ct(data: bytes) -> bool:
    """The NCI EVS file is tab-delimited and starts with its column header (an error page does not)."""
    return data.lstrip(b"\xef\xbb\xbf").startswith(CT_HEADER.encode("ascii"))


def problem(data: bytes, size: int) -> str:
    """Why these bytes are not the CT file, or "" when they look right."""
    if not looks_like_ct(data):
        return f"does not start with the CT header (first bytes: {data[:60]!r})"
    if size != CT_SIZE:
        return f"has {size} bytes, expected {CT_SIZE}"
    return ""


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def read_version(path: Path) -> dict[str, str]:
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.startswith("#"):
            key, value = line.split("=", 1)
            out[key.strip()] = value.strip()
    return out


def write_version(path: Path, digest: str) -> None:
    path.write_text(
        "# NCI EVS SDTM Controlled Terminology used for mapping (downloaded by make reference, not committed)\n"
        f"date = {CT_DATE}\nurl = {CT_URL}\nfile = {CT_FILE}\nsha256 = {digest}\n",
        encoding="utf-8",
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", type=Path, default=Path("reference"))
    args = parser.parse_args(argv)
    target = args.dir / CT_FILE
    version_file = args.dir / "ct_version.txt"
    if not target.exists():
        print(f"downloading {CT_URL}")
        with urllib.request.urlopen(CT_URL, timeout=120) as resp:
            data = resp.read()
        why = problem(data, len(data))
        if why:
            print(f"{CT_URL} did not return the SDTM CT text file: it {why}; nothing written", file=sys.stderr)
            return 1
        target.write_bytes(data)
    why = problem(target.read_bytes()[:200], target.stat().st_size)
    if why:
        print(f"{target} is not the SDTM CT text file: it {why}; delete it and run make reference", file=sys.stderr)
        return 1
    digest = sha256(target)
    if not version_file.exists():
        write_version(version_file, digest)
        print(f"wrote {version_file} (sha256 {digest}); review and commit it")
        return 0
    expected = read_version(version_file).get("sha256")
    if expected != digest:
        print(f"SHA-256 mismatch for {target}: expected {expected}, got {digest}", file=sys.stderr)
        return 1
    print(f"{target}: SHA-256 OK ({digest})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
