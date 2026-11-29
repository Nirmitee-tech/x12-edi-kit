"""Unit of measure codes (X12 element 355). Unknown codes are refused, not guessed."""
from .errors import ValidationError

X12_UOM = {
    "EA": "each", "BX": "box", "CA": "case", "PK": "package", "DZ": "dozen", "BG": "bag",
    "BT": "bottle", "CT": "carton", "KT": "kit", "PR": "pair", "RL": "roll", "TU": "tube",
    "VI": "vial", "SH": "sheet", "PC": "piece", "SE": "set", "TB": "tablet", "UN": "unit",
}
ALIASES = {"EACH": "EA", "BOX": "BX", "CASE": "CA", "CS": "CA", "PACK": "PK", "PKG": "PK", "DOZEN": "DZ",
           "BAG": "BG", "BOTTLE": "BT", "CARTON": "CT", "KIT": "KT", "PAIR": "PR", "ROLL": "RL",
           "TUBE": "TU", "VIAL": "VI", "PIECE": "PC", "SET": "SE", "UNIT": "UN"}


def to_x12_uom(value: str) -> str:
    code = (value or "").strip().upper()
    code = ALIASES.get(code, code)
    if code not in X12_UOM:
        raise ValidationError(f"Unit of measure {value!r} has no X12 code. Map it before sending.")
    return code
