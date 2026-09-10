"""
Convert the GNU Radio wiki "Summary Of Features For Some SDRs" table into a
JSON array.

Source:
    https://wiki.gnuradio.org/index.php/Hardware

Usage:
    uv run gnuradio_hw_to_json.py input.html output.json

Notes:
- The wiki table is transposed: each *row* is a feature and each *column*
  (after the first) is an SDR device. The output is one JSON object per
  device, keyed by snake_case feature names, plus a "model" field.
- The first header cell and the first cell of every row are the feature
  labels; everything else is device data.
- Empty / dash cells ("", "-", "–", "—") become JSON null.
- Cells containing only "Yes"/"No" (any case) become boolean true/false.
- Plain-integer cells are converted to int.
- HTML entities (e.g. "&lt;3.5") are decoded by BeautifulSoup.
"""

import json
import re
import sys

from bs4 import BeautifulSoup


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
    if text.lower() == "yes":
        return True
    if text.lower() == "no":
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

    rows = table.find_all("tr")
    if not rows:
        raise ValueError("Table has no rows.")

    # --- header row: first <th> is blank, the rest are device names ---
    header_cells = rows[0].find_all(["th", "td"])
    device_names = [c.get_text(strip=True) for c in header_cells[1:]]

    records = [{"model": name} for name in device_names]

    # --- feature rows ---
    for tr in rows[1:]:
        cells = tr.find_all(["td", "th"])
        if len(cells) < 2:
            continue

        key = to_snake_case(cells[0].get_text(strip=True))
        if not key:
            continue

        values = cells[1:]
        for i, record in enumerate(records):
            raw = values[i].get_text(strip=True) if i < len(values) else ""
            record[key] = normalize_cell(raw)

    return records


def main():
    if len(sys.argv) != 3:
        print("Usage: uv run gnuradio_hw_to_json.py input.html output.json")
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
