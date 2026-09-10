"""Mirror every Nuand product page listed in output.json into ./pages/
so to_sdr_info_schema.py can read frequency range and documentation
links offline.

Usage:
    uv run fetch_pages.py
"""

import json
from pathlib import Path

from sdr_prices.fetch import fetch_many

HERE = Path(__file__).parent


def main() -> None:
    records = json.loads((HERE / "output.json").read_text(encoding="utf-8"))
    urls = sorted({r["url"] for r in records if r.get("url")})
    fetch_many(urls, HERE / "pages", pause=3.0)


if __name__ == "__main__":
    main()
