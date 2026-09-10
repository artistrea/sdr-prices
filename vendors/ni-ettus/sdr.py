"""
Convert the NI/Ettus product-list HTML table into a JSON array.

Usage:
    uv run sdr.py input.html output.json

Notes:
- The table has a hidden filter-row (class "product-list-table__filter-row")
  right after the header row, which is skipped.
- Header labels are cleaned (tooltip/icon text stripped) and turned into
  snake_case keys.
- Empty-dash cells ("-", "—", "") become JSON null.
- Cells containing only "Yes"/"No" become boolean true/false.
- Numeric-looking cells (plain integers) are converted to int.
"""

import json
import re
import sys
from urllib.parse import urljoin

from bs4 import BeautifulSoup

# The saved table comes from this catalog page; relative product links in
# the part-number column are resolved against it.
CATALOG_URL = "https://www.ni.com/en/shop/hardware/catalog/software-defined-radios"


def clean_header_text(th) -> str:
    """Extract just the visible header label, ignoring tooltip/icon markup."""
    content_div = th.select_one(".product-list-table__header-content")
    if content_div is None:
        return th.get_text(strip=True)

    # The header content div may contain a nested tooltip/popover span;
    # grab only the direct text nodes of content_div (not the popover).
    text_parts = []
    for node in content_div.children:
        if getattr(node, "name", None) == "span":
            # this is the tooltip/popover wrapper - skip it entirely
            continue
        if isinstance(node, str):
            text_parts.append(node)
        else:
            text_parts.append(node.get_text())
    label = "".join(text_parts).strip()
    return label or th.get_text(strip=True)


def to_snake_case(label: str) -> str:
    label = label.strip()
    label = re.sub(r"[^\w\s]", "", label)   # drop punctuation
    label = re.sub(r"\s+", "_", label)      # spaces -> underscores
    return label.lower()


def normalize_cell(text: str):
    """Turn a raw cell string into a JSON-friendly Python value."""
    text = text.strip()

    if text in ("", "-", "—", "–"):
        return None
    if text in ("Yes", "yes"):
        return True
    if text in ("No", "no"):
        return False
    if re.fullmatch(r"-?\d+", text):
        return int(text)
    if re.fullmatch(r"-?\d+\.\d+", text):
        return float(text)
    return text


def parse_table(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    table = soup.find("table")
    if table is None:
        raise ValueError("No <table> found in the given HTML.")

    # --- headers ---
    header_row = table.find("thead").find("tr")
    headers = []
    for i, th in enumerate(header_row.find_all("th")):
        label = clean_header_text(th)
        key = to_snake_case(label)
        headers.append(key if key else f"col_{i}")

    # --- body rows ---
    records = []
    body = table.find("tbody")
    for tr in body.find_all("tr"):
        if "product-list-table__filter-row" in tr.get("class", []):
            continue  # skip the filter/search row

        cells = tr.find_all("td")
        if not cells or len(cells) != len(headers):
            continue  # malformed/unexpected row shape, skip defensively

        record = {}
        for i, (header, td) in enumerate(zip(headers, cells)):
            if i == 0:
                continue  # bookmark/star button column, not real data
            record[header] = normalize_cell(td.get_text(strip=True))

        # The part-number cell links to the product/purchase page.
        link = tr.select_one("a.product-list-table__part-number-link")
        record["purchase_url"] = (
            urljoin(CATALOG_URL, link["href"]) if link and link.get("href") else None
        )
        records.append(record)

    return records


def main():
    if len(sys.argv) != 3:
        print("Usage: uv run srd.py input.html output.json")
        sys.exit(1)

    input_path, output_path = sys.argv[1], sys.argv[2]

    with open(input_path, "r", encoding="utf-8") as f:
        html = f.read()

    records = parse_table(html)

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(records, f, indent=2, ensure_ascii=False)

    print(f"Wrote {len(records)} records to {output_path}")


if __name__ == "__main__":
    main()
