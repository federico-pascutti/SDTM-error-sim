"""ASCII text for SDTM (FDA Study Data Technical Conformance Guide, section 3.1.5).

Raw data keep the accents as the site typed them. Mapping to SDTM removes them with to_ascii and nothing else:
the letters stay, only the diacritics go (náuseas -> nauseas, losartán -> losartan).
"""

import unicodedata


def to_ascii(text: str) -> str:
    """Remove diacritics; any other non-ASCII character is an error, never dropped silently."""
    decomposed = unicodedata.normalize("NFD", text)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    if not stripped.isascii():
        bad = sorted({ch for ch in stripped if not ch.isascii()})
        raise ValueError(f"non-ASCII character(s) {bad} in {text!r}")
    return stripped
