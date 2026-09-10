"""Best-effort helpers for turning messy vendor strings into the typed
values ``SDRInfoSchema`` expects. Everything here is forgiving: on
anything unexpected it returns ``None`` rather than raising, because the
raw string is always kept alongside the parsed value.
"""

import re

_NULLISH = {"", "-", "—", "–", "n/a", "na", "none", "null", "tbd", "?", "*"}

_UNIT_HZ = {"hz": 1.0, "khz": 1e3, "mhz": 1e6, "ghz": 1e9}

_FREQ_TOKEN = re.compile(r"(\d+(?:\.\d+)?)\s*(ghz|mhz|khz|hz)", re.I)
# "24 - 1766 MHz" / "30 – 3800 MHz": two bare numbers sharing one trailing unit
_FREQ_SHARED_UNIT = re.compile(
    r"(\d+(?:\.\d+)?)\s*[-–—]\s*(\d+(?:\.\d+)?)\s*(ghz|mhz|khz|hz)", re.I
)
_FREQ_RANGE_STR = re.compile(
    r"(\d+(?:\.\d+)?\s*(?:ghz|mhz|khz|hz))\s*(?:to|through|-|–|—|–|\.\.\.?)\s*"
    r"(\d+(?:\.\d+)?\s*(?:ghz|mhz|khz|hz))",
    re.I,
)
_UPPER_BOUND = re.compile(r"up to|max|≤|<=|below|under", re.I)
_PRICE_TOKEN = re.compile(r"\$\s*([\d,]+(?:\.\d+)?)|([\d,]+(?:\.\d+)?)\s*(?:\$|usd)", re.I)
_BITS = re.compile(r"(\d+)\s*[-\s]?bit", re.I)
_MIMO = re.compile(r"(\d+)\s*[x×]\s*(\d+)\s*mimo", re.I)


def clean(value):
    """Strip a string and map placeholder junk to ``None``. Non-strings
    pass through untouched."""
    if not isinstance(value, str):
        return value
    v = value.strip()
    return None if v.lower() in _NULLISH else v


def _hz(match) -> float:
    return float(match.group(1)) * _UNIT_HZ[match.group(2).lower()]


def parse_freq_range(text) -> tuple[float | None, float | None]:
    """``(min_hz, max_hz)`` from strings like ``"70 MHz - 6 GHz"``.

    Uses the first two frequency tokens found. A lone token counts as an
    upper bound when the text says so ("up to 6 GHz"), otherwise as an
    exact point.
    """
    text = clean(text)
    if not isinstance(text, str):
        return (None, None)

    vals = [_hz(m) for m in _FREQ_TOKEN.finditer(text)]
    if len(vals) >= 2:
        a, b = vals[0], vals[1]
        return (min(a, b), max(a, b))

    shared = _FREQ_SHARED_UNIT.search(text)
    if shared:
        unit = _UNIT_HZ[shared.group(3).lower()]
        a, b = float(shared.group(1)) * unit, float(shared.group(2)) * unit
        return (min(a, b), max(a, b))

    if len(vals) == 1:
        return (None, vals[0]) if _UPPER_BOUND.search(text) else (vals[0], vals[0])
    return (None, None)


def find_freq_range_str(text) -> str | None:
    """Pull a human ``"47MHz to 6GHz"`` substring back out of free text,
    normalised to ``"47MHz - 6GHz"``."""
    text = clean(text)
    if not isinstance(text, str):
        return None
    m = _FREQ_RANGE_STR.search(text)
    return f"{m.group(1).strip()} - {m.group(2).strip()}" if m else None


def parse_price_usd(text) -> tuple[float | None, float | None, str | None]:
    """``(min, max, raw)`` — pulls every dollar amount out of a messy price
    string. A bare number is treated as a single price."""
    if text is None:
        return (None, None, None)
    if isinstance(text, (int, float)) and not isinstance(text, bool):
        return (float(text), float(text), None)
    raw = clean(text)
    if not isinstance(raw, str):
        return (None, None, None)
    vals = []
    for m in _PRICE_TOKEN.finditer(raw):
        try:
            vals.append(float((m.group(1) or m.group(2)).replace(",", "")))
        except (ValueError, AttributeError):
            pass
    if not vals:
        # last resort: a lone unmarked integer like "700"
        m = re.fullmatch(r"\s*([\d,]+(?:\.\d+)?)\s*", raw)
        if m:
            vals.append(float(m.group(1).replace(",", "")))
    if not vals:
        return (None, None, raw)
    return (min(vals), max(vals), raw)


def parse_bits(text) -> int | None:
    text = clean(text)
    if isinstance(text, bool):
        return None
    if isinstance(text, (int, float)):
        return int(text)
    if not isinstance(text, str):
        return None
    m = _BITS.search(text)
    if m:
        return int(m.group(1))
    m = re.search(r"\d+", text)
    return int(m.group(0)) if m else None


def parse_bool(value) -> bool | None:
    """Yes/no-ish text to bool. Ambiguous values ("optional", "addon")
    return ``None``."""
    if isinstance(value, bool):
        return value
    v = clean(value)
    if not isinstance(v, str):
        return None
    s = v.lower()
    if s in {"yes", "y", "true", "on board", "onboard", "on-board", "integrated",
             "included", "standard", "built-in", "builtin"}:
        return True
    if s in {"no", "n", "false"}:
        return False
    return None


def norm_duplex(value) -> str | None:
    """-> one of full / half / rx-only / tx-only, or None."""
    if value is False:
        return None
    v = clean(value)
    if v is None:
        return None
    s = str(v).lower()
    if "half" in s:
        return "half"
    if "rx only" in s or "rx-only" in s or "receive only" in s or "receive-only" in s:
        return "rx-only"
    if "tx only" in s or "tx-only" in s or "transmit only" in s:
        return "tx-only"
    if "full" in s or "duplex" in s:
        return "full"
    return None


def norm_open_source(value) -> str | None:
    if value is None:
        return None
    if value is False:
        return "no"
    v = clean(value)
    if v is None:
        return None
    s = str(v).strip().lower()
    return "no" if s in {"no", "none", "closed", "proprietary"} else s


def parse_mimo(text) -> tuple[int | None, int | None]:
    """``(rx, tx)`` from an ``"NxM MIMO"`` mention in free text."""
    text = clean(text)
    if not isinstance(text, str):
        return (None, None)
    m = _MIMO.search(text)
    return (int(m.group(1)), int(m.group(2))) if m else (None, None)
