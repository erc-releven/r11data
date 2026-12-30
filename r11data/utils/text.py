"""Text utilities for R11Data."""

import unicodedata


def nfc(value: object) -> str | None:
    """Return value as an NFC-normalised string; None stays None."""
    return None if value is None else unicodedata.normalize("NFC", str(value))
