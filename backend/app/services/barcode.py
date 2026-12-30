"""EAN-13 helpers. Internally generated barcodes use the 200-299 in-store prefix range,
so they can never collide with a manufacturer's EAN."""
import re

BARCODE_PATTERN = re.compile(r"^\d{8,14}$")


def ean13_check_digit(digits12: str) -> str:
    assert len(digits12) == 12 and digits12.isdigit()
    total = sum(int(d) * (1 if i % 2 == 0 else 3) for i, d in enumerate(digits12))
    return str((10 - total % 10) % 10)


def internal_barcode(variant_id: int) -> str:
    """Deterministic EAN-13 for a variant: '200' + zero-padded id + check digit."""
    base = f"200{variant_id:09d}"
    return base + ean13_check_digit(base)


def valid_barcode(value: str) -> bool:
    return bool(BARCODE_PATTERN.match(value))
