"""Mirror the NI product pages for the standalone USRP SDRs into ./pages/
so to_sdr_info_schema.py can pick up the specifications/datasheet link
offline. (NI does not publish prices, so those still won't be here.)

Usage:
    uv run fetch_pages.py
"""

import json
from pathlib import Path

from sdr_prices.fetch import fetch_many

HERE = Path(__file__).parent
KEEP_PRODUCT = "USRP Software Defined Radio"


def main() -> None:
    records = json.loads((HERE / "output.json").read_text(encoding="utf-8"))
    urls = sorted(
        {
            r["purchase_url"].split("#", 1)[0]
            for r in records
            if r.get("purchase_url") and KEEP_PRODUCT in (r.get("product") or "")
        }
    )
    fetch_many(urls, HERE / "pages", pause=3.0)


if __name__ == "__main__":
    main()
