"""Convert a crowdsupply/output.json record (Crowd Supply "Software-Defined
Radios" category listing) into an SDRInfoSchema.

The category tile itself carries almost nothing hard - name, one-line
summary, funding/availability, and the project URL. Everything else
(price, real frequency range, documentation link) is read from the
mirrored project page in ``pages/<page_name>.html`` when it exists; run
``uv run fetch_pages.py`` to populate that directory. Without the mirror
the converter still works, just with more ``None`` fields.
"""

import re
from pathlib import Path

from bs4 import BeautifulSoup

from sdr_prices import SDRInfoSchema
from sdr_prices.fetch import page_name
from sdr_prices.overrides import apply_overrides, load_overrides
from sdr_prices.parsing import clean, find_freq_range_str, parse_freq_range

HERE = Path(__file__).parent
PAGES = HERE / "pages"
_OVERRIDES = load_overrides(HERE / "overrides.json")

_MANUFACTURER = {
    "krakenrf": "KrakenRF",
    "lime-micro": "Lime Microsystems",
    "cariboulabs": "CaribouLabs",
    "signalens": "SignalLens",
    "wavelet-lab": "Wavelet Lab",
    "microphase-technology": "MicroPhase Technology",
    "puzhi": "Puzhi",
    "scale-rf": "Scale RF",
    "htwave": "HTWave",
    "xtal-hart-tech": "Xtal Hart Tech",
    "deepsea-developments": "DeepSea Developments",
    "dragon-labs": "Dragon Labs",
}

_FORM_FACTORS = [
    (r"\bm\.?2\b", "M.2"),
    (r"mini[\s-]?pcie|mpcie", "Mini PCIe"),
    (r"\bpcie\b", "PCIe"),
    (r"raspberry pi hat|rpi hat|\bhat\b", "Raspberry Pi HAT"),
    (r"usb (?:stick|dongle)|dongle", "USB stick"),
    (r"\bpxie?\b", "PXI"),
]

_FREQ_LABEL = re.compile(r"freq(uency)?\s*range|tuning\s*range|rf\s*frequency|^frequency$", re.I)
_FREQ_VALUE = re.compile(r"\d.*(?:khz|mhz|ghz)", re.I)
_DOC_HEADING = re.compile(r"document|support|resources", re.I)


def _manufacturer(creator: str | None) -> str | None:
    if not creator:
        return None
    return _MANUFACTURER.get(creator, creator.replace("-", " ").title())


def _form_factor(summary: str | None) -> str | None:
    if not summary:
        return None
    for pattern, label in _FORM_FACTORS:
        if re.search(pattern, summary, re.I):
            return label
    return None


def _availability(value: str | None) -> str | None:
    v = clean(value)
    if not v:
        return None
    return re.sub(r"\s*now$", "", v.strip(), flags=re.I).lower()


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (text or "").lower())


def _page_soup(url: str | None) -> BeautifulSoup | None:
    if not url:
        return None
    path = PAGES / f"{page_name(url)}.html"
    if not path.exists():
        return None
    return BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")


def _page_price(soup: BeautifulSoup, model: str) -> float | None:
    """First ``div.product`` matching the page title, else the first one."""
    products = soup.select("div.product")
    if not products:
        return None
    target = _norm(model)
    chosen = None
    for prod in products:
        name_el = prod.select_one("h1, h2, h3, h4, .product-name, a")
        if name_el and _norm(name_el.get_text()) == target:
            chosen = prod
            break
    chosen = chosen or products[0]
    num = chosen.select_one(".product-price-number")
    if not num:
        return None
    digits = re.sub(r"[^\d.]", "", num.get_text())
    return float(digits) if digits else None


_ZERO_WIDTH = re.compile("[\u200b-\u200f\u202a-\u202e\u2060\ufeff]")
_TRAILING_FOOTNOTE = re.compile("[\u00b9\u00b2\u00b3\u2070-\u209f*\u2020\u2021]+\\s*$")


def _clean_cell(text: str) -> str:
    text = _ZERO_WIDTH.sub("", text)
    text = _TRAILING_FOOTNOTE.sub("", text)
    return re.sub(r"\s+", " ", text).strip()


def _page_freq_range(soup: BeautifulSoup, model: str) -> str | None:
    """The frequency row of a spec/comparison table, read from *this*
    product's column - matched by the table header, since the product is
    often the last column, not the first."""
    target = _norm(model)

    for table in soup.select("table"):
        rows = table.select("tr")
        if len(rows) < 2:
            continue

        freq_row = next(
            (
                r.find_all(["td", "th"])
                for r in rows
                if r.find_all(["td", "th"])
                and _FREQ_LABEL.search(r.find_all(["td", "th"])[0].get_text(" ", strip=True))
            ),
            None,
        )
        if not freq_row:
            continue

        header = rows[0].find_all(["td", "th"])
        header_norm = [_norm(c.get_text()) for c in header]
        # freq rows carry a label cell at index 0; the header may or may not
        shift = 0 if (header_norm and header_norm[0] == "") else 1

        # score every column; a longer, more exact header match wins so
        # "LimeSDR Mini" beats the "LimeSDR" column sitting next to it
        best = (0, -1, None)  # (score, name_len, col)
        for i, name in enumerate(header_norm):
            if not name:
                continue
            if name == target:
                score = 3
            elif len(target) >= 5 and name.startswith(target):
                score = 2
            elif len(name) >= 5 and target.startswith(name):
                score = 1
            else:
                continue
            if (score, len(name)) > (best[0], best[1]):
                best = (score, len(name), i)

        if best[2] is None:
            continue

        idx = best[2] + shift
        if idx < len(freq_row):
            value = _clean_cell(freq_row[idx].get_text(" ", strip=True))
            if _FREQ_VALUE.search(value):
                return value
    return None


def _page_datasheet(soup: BeautifulSoup) -> str | None:
    """Best "documentation" link in the Support & Documentation section."""
    heading = next(
        (h for h in soup.select("h1, h2, h3") if _DOC_HEADING.search(h.get_text())),
        None,
    )
    if heading is None:
        return None

    links = []
    for a in heading.find_all_next("a", href=True):
        href = a["href"].strip()
        if not href.startswith("http") or "crowdsupply.com" in href:
            continue
        links.append((a.get_text(" ", strip=True).lower(), href))
        if len(links) >= 12:
            break

    def pick(pred):
        return next((h for t, h in links if pred(t, h)), None)

    return (
        pick(lambda t, h: "documentation" in t)
        or pick(lambda t, h: any(k in t for k in ("wiki", "quick start", "user guide", "getting started", "user manual")))
        or pick(lambda t, h: any(k in h.lower() for k in ("readthedocs", "docs.", "/docs", ".pdf")))
        or (links[0][1] if links else None)
    )


def to_sdr_info_schema(record: dict) -> SDRInfoSchema | None:
    if record.get("is_sdr") is False:
        return None

    name = clean(record.get("name"))
    if not name:
        return None
    availability = _availability(record.get("availability"))

    if availability == "coming soon":
        print("WARN: Crowdsupply is ignoring 'Coming Soon' SDRs")
        return None

    summary = clean(record.get("summary"))
    pid = record.get("project_id")

    # --- enrich from the mirrored project page, if we have it ---
    price_min = price_max = None
    freq_raw = find_freq_range_str(summary)
    f_min, f_max = parse_freq_range(summary)
    datasheet_url = None

    soup = _page_soup(record.get("url"))
    if soup is not None:
        price = _page_price(soup, name)
        if price is not None:
            price_min = price_max = price

        page_freq = _page_freq_range(soup, name)
        if page_freq:
            freq_raw = page_freq
            pf_min, pf_max = parse_freq_range(page_freq)
            f_min, f_max = pf_min or f_min, pf_max or f_max

        datasheet_url = _page_datasheet(soup)

    extra = {
        k: record[k]
        for k in ("program", "funded", "funded_percent", "raised_usd",
                  "backers", "updates")
        if record.get(k) is not None
    }

    schema = SDRInfoSchema(
        model=name,
        manufacturer=_manufacturer(clean(record.get("creator"))),
        source="crowdsupply",
        sku=str(pid) if pid is not None else None,
        description=summary,
        rf_frequency_range=freq_raw,
        freq_min_hz=f_min,
        freq_max_hz=f_max,
        form_factor=_form_factor(summary),
        availability=availability,
        price_usd_min=price_min,
        price_usd_max=price_max,
        price_raw=None,
        purchase_url=clean(record.get("url")),
        datasheet_url=datasheet_url,
        image_url=clean(record.get("image_url")),
        extra=extra,
    )
    return apply_overrides(schema, _OVERRIDES)
