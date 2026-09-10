"""Convert a nuand/output.json record (WooCommerce shop listing) into an
SDRInfoSchema.

The shop listing has price + purchase URL but few specs. Frequency range
and a datasheet link are read from the mirrored product page in
``pages/<page_name>.html`` when present (run ``uv run fetch_pages.py``),
falling back to whatever the listing description happens to mention.
"""

import re
from pathlib import Path

from bs4 import BeautifulSoup

from sdr_prices import SDRInfoSchema
from sdr_prices.fetch import page_name
from sdr_prices.overrides import apply_overrides, load_overrides
from sdr_prices.parsing import (
    clean,
    find_freq_range_str,
    parse_freq_range,
    parse_mimo,
    parse_price_usd,
)

HERE = Path(__file__).parent
PAGES = HERE / "pages"
_OVERRIDES = load_overrides(HERE / "overrides.json")


def _interface(text: str | None) -> str | None:
    if not text:
        return None
    if re.search(r"usb\s*3", text, re.I):
        return "USB 3.0"
    if re.search(r"usb\s*2", text, re.I):
        return "USB 2.0"
    return None


def _sample_rate(text: str | None) -> str | None:
    if not text:
        return None
    m = re.search(r"([\d.]+\s*[MGk]?Hz)\s*(?:sampling|sample)", text, re.I)
    return m.group(1).strip() if m else None


def _page_soup(url: str | None) -> BeautifulSoup | None:
    if not url:
        return None
    path = PAGES / f"{page_name(url)}.html"
    if not path.exists():
        return None
    return BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")


def _page_datasheet(soup: BeautifulSoup) -> str | None:
    links = [
        (a.get_text(" ", strip=True).lower(), a["href"].strip())
        for a in soup.select("a[href]")
        if a.get("href", "").strip()
    ]

    def pick(pred):
        return next((h for t, h in links if pred(t, h)), None)

    return (
        pick(lambda t, h: "datasheet" in t and h.lower().endswith(".pdf"))
        or pick(lambda t, h: "product brief" in t and h.lower().endswith(".pdf"))
        or pick(lambda t, h: "brief" in t and h.lower().endswith(".pdf"))
        or pick(lambda t, h: h.lower().endswith(".pdf") and "schematic" not in t)
    )


def to_sdr_info_schema(record: dict) -> SDRInfoSchema | None:
    if record.get("is_sdr") is False:
        return None

    name = clean(record.get("name"))
    if not name:
        return None

    desc = clean(record.get("description"))
    p_min, p_max, p_raw = parse_price_usd(record.get("price_usd"))
    f_min, f_max = parse_freq_range(desc)
    freq_raw = find_freq_range_str(desc)
    rx, tx = parse_mimo(desc)
    datasheet_url = None

    soup = _page_soup(record.get("url"))
    if soup is not None:
        page_range = find_freq_range_str(soup.get_text(" ", strip=True))
        if page_range:
            freq_raw = page_range
            pf_min, pf_max = parse_freq_range(page_range)
            f_min, f_max = pf_min or f_min, pf_max or f_max
        datasheet_url = _page_datasheet(soup)

    schema = SDRInfoSchema(
        model=name,
        manufacturer="Nuand",
        source="nuand",
        sku=clean(record.get("sku")),
        description=desc,
        rf_frequency_range=freq_raw,
        freq_min_hz=f_min,
        freq_max_hz=f_max,
        sample_rate=_sample_rate(desc),
        rx_channels=rx,
        tx_channels=tx,
        duplex="full" if (rx and tx) else None,
        interface=_interface(desc),
        open_source_level="schematic & firmware",  # bladeRF: HDL + host open, RF chip closed
        price_usd_min=p_min,
        price_usd_max=p_max,
        price_raw=p_raw,
        purchase_url=clean(record.get("url")),
        datasheet_url=datasheet_url,
        image_url=clean(record.get("image_url")),
    )
    return apply_overrides(schema, _OVERRIDES)
