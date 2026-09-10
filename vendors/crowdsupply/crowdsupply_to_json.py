"""
Parse a Crowd Supply category listing (https://www.crowdsupply.com, the
"Software-Defined Radios" category page) and keep only entries that are
actual SDR boards/platforms - dropping antennas, dishes, rotators, LNAs,
front-end modules, carrier/companion boards, enclosures, signal
generators, etc.

Usage:
    uv run crowdsupply_to_json.py input.html output.json

Input:
    The saved HTML of the category page. Each product is an
    <a class="project-tile"> with an <h3> name, a <p> one-line summary,
    an optional "Part of <program>" label, a funding/availability
    status bar, and (when funded) a factoids block with raised/backers/
    updates. The listing page does NOT expose a price.

Filtering strategy (name + summary, case-insensitive):
    keep if it mentions "SDR" or "software-defined radio"
    AND it does not mention an accessory keyword
        (case, enclosure, carrier/adapter/companion board, front end,
         LNA, LNB, antenna, dish, rotator, bias power, signal generator,
         frequency shifter, amplifier)
"""

import json
import re
import sys

from bs4 import BeautifulSoup

BASE_URL = "https://www.crowdsupply.com"

SDR_RE = re.compile(r"sdr|software[\s-]?defined radio", re.I)
ACCESSORY_RE = re.compile(
    r"\bcase\b|enclosure|carrier board|adapter board|companion board"
    r"|front[\s-]?end|\blnb\b|\blna\b|antenna|rotator|\bdish\b"
    r"|bias power|signal generator|frequency[\s-]?shifter|amplifier",
    re.I,
)


def is_sdr(name: str, summary: str) -> bool:
    text = f"{name} {summary}"
    return bool(SDR_RE.search(text)) and not bool(ACCESSORY_RE.search(text))


def abs_url(path: str | None) -> str | None:
    if not path:
        return None
    return path if path.startswith("http") else BASE_URL + path


def parse_int(text: str | None) -> int | None:
    if not text:
        return None
    digits = re.sub(r"[^\d]", "", text)
    return int(digits) if digits else None


def parse_status_bar(tile) -> dict:
    """Split the status bar into funding info and an availability label."""
    bar = tile.select_one(".status-bar")
    parts = (
        [d.get_text(" ", strip=True) for d in bar.select(":scope > div")]
        if bar
        else []
    )

    funded = any("funded" in p.lower() for p in parts)
    funded_percent = None
    availability_parts = []
    for p in parts:
        m = re.search(r"([\d,]+)\s*%", p)
        if m:
            funded_percent = int(m.group(1).replace(",", ""))
        # drop the "NNN % Funded!" / bare "Funded!" chunk from availability
        if "funded" in p.lower():
            continue
        availability_parts.append(p)

    availability = "; ".join(availability_parts) or None
    return {
        "funded": funded,
        "funded_percent": funded_percent,
        "availability": availability,
    }


def parse_factoids(tile) -> dict:
    """raised / backers / updates - only present on funded projects."""
    out = {"raised_usd": None, "backers": None, "updates": None}
    for fact in tile.select(".factoids .fact"):
        label = fact.select_one(".fact-label")
        number = fact.select_one(".fact-number")
        if not label or not number:
            continue
        key = label.get_text(strip=True).lower()
        if key == "raised":
            out["raised_usd"] = parse_int(number.get_text(strip=True))
        elif key in ("backers", "updates"):
            out[key] = parse_int(number.get_text(strip=True))
    return out


def parse_tiles(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    products = []

    for tile in soup.select("a.project-tile"):
        h3 = tile.select_one("h3")
        summary_tag = tile.select_one(".project-tile-overview p")
        if h3 is None or summary_tag is None:
            continue

        name = h3.get_text(strip=True)
        summary = summary_tag.get_text(strip=True)
        href = tile.get("href", "").strip()
        creator = href.strip("/").split("/")[0] if href else None

        program = None
        prog_tag = tile.select_one(".project-tile-program")
        if prog_tag is not None:
            program = re.sub(
                r"^\s*part of\s*", "", prog_tag.get_text(" ", strip=True), flags=re.I
            ).strip() or None

        img = tile.select_one("img")

        record = {
            "name": name,
            "creator": creator,
            "url": abs_url(href),
            "project_id": parse_int(tile.get("data-project-id")),
            "summary": summary,
            "program": program,
            "image_url": abs_url(img.get("src") if img else None),
            "is_sdr": is_sdr(name, summary),
        }
        record.update(parse_status_bar(tile))
        record.update(parse_factoids(tile))
        products.append(record)

    return products


def main():
    if len(sys.argv) != 3:
        print("Usage: uv run crowdsupply_to_json.py input.html output.json")
        sys.exit(1)

    input_path, output_path = sys.argv[1], sys.argv[2]

    with open(input_path, "r", encoding="utf-8") as f:
        html = f.read()

    all_products = parse_tiles(html)
    sdr_only = [p for p in all_products if p["is_sdr"]]

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(sdr_only, f, indent=2, ensure_ascii=False)

    print(
        f"Found {len(all_products)} listings total, "
        f"{len(sdr_only)} classified as SDR."
    )
    print(f"Wrote SDR-only list to {output_path}")


if __name__ == "__main__":
    main()
