"""Convert a ni-ettus/output.json record (NI "Software Defined Radios"
catalog table) into an SDRInfoSchema.

The catalog table also lists things that are not standalone SDRs -
daughterboards, motherboards, FlexRIO IF transceiver modules and adapter
modules. Those are dropped (return ``None``); only USRP software defined
radio devices are kept.
"""

import re
from pathlib import Path

from bs4 import BeautifulSoup

from sdr_prices import SDRInfoSchema
from sdr_prices.fetch import page_name
from sdr_prices.overrides import apply_overrides, load_overrides
from sdr_prices.parsing import clean, parse_bool, parse_freq_range

_KEEP_PRODUCT = "USRP Software Defined Radio"

HERE = Path(__file__).parent
PAGES = HERE / "pages"
_OVERRIDES = load_overrides(HERE / "overrides.json")

_SPEC_LINK_TEXT = re.compile(r"specifications?\s*$", re.I)
_SPEC_LINK_HREF = re.compile(r"ni\.com/docs/.*spec", re.I)


def _page_datasheet(purchase_url: str | None) -> str | None:
    """The 'Specifications' link on the mirrored NI product page, if we
    fetched it (uv run fetch_pages.py)."""
    if not purchase_url:
        return None
    path = PAGES / f"{page_name(purchase_url.split('#', 1)[0])}.html"
    if not path.exists():
        return None
    soup = BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")
    for a in soup.select("a[href]"):
        href = a.get("href", "").strip()
        if _SPEC_LINK_TEXT.search(a.get_text(" ", strip=True)) or _SPEC_LINK_HREF.search(href):
            return href
    return None


def to_sdr_info_schema(record: dict) -> SDRInfoSchema | None:
    product = record.get("product") or ""
    if _KEEP_PRODUCT not in product:
        return None  # daughterboard / motherboard / FlexRIO / adapter module

    model = clean(record.get("model")) or ""
    model = re.sub(r"\s*New Release$", "", model, flags=re.I).strip()
    if not model:
        return None

    freq_raw = clean(record.get("rf_frequency_range"))
    f_min, f_max = parse_freq_range(freq_raw)

    rx = record.get("number_of_input_channels")
    tx = record.get("number_of_output_channels")
    rx = rx if isinstance(rx, int) else None
    tx = tx if isinstance(tx, int) else None

    duplex = None
    if tx == 0 and rx:
        duplex = "rx-only"
    elif rx and tx:
        duplex = "full"

    extra = {
        k: record[k]
        for k in ("reconfigurable", "supports_peer_to_peer_streaming", "product")
        if record.get(k) is not None
    }

    schema = SDRInfoSchema(
        model=model,
        manufacturer="Ettus Research / NI",
        source="ni-ettus",
        sku=clean(record.get("part_number")),
        rf_frequency_range=freq_raw,
        freq_min_hz=f_min,
        freq_max_hz=f_max,
        instantaneous_bandwidth=clean(
            record.get("rf_transceiver_instantaneous_input_bandwidth")
        ),
        tx_power=clean(record.get("maximum_output_power")),
        rx_channels=rx,
        tx_channels=tx,
        duplex=duplex,
        gps=parse_bool(record.get("gpsdo")),
        interface=clean(record.get("bus_connection")),
        purchase_url=clean(record.get("purchase_url")),
        datasheet_url=_page_datasheet(record.get("purchase_url")),
        extra=extra,
    )
    return apply_overrides(schema, _OVERRIDES)
