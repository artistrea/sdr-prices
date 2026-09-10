"""
Parse the Nuand shop product-listing HTML (WooCommerce) and keep only
items that are actual SDR boards (not accessories, cables, cases, etc).

Usage:
    uv run nuand_shop_to_json.py input.html output.json

Filtering strategy:
    Based on product name only:
      - keep if "bladerf" appears in the name (case-insensitive)
      - drop if "case" appears in the name (case-insensitive), even if
        "bladerf" is also present (e.g. "bladeRF Carrying Case")
"""

import sys
import re
import json
from bs4 import BeautifulSoup


def is_sdr_by_name(name: str) -> bool:
    name_lower = name.lower()
    has_bladerf = "bladerf" in name_lower
    has_case = "case" in name_lower
    has_calibration = "calibration" in name_lower
    return has_bladerf and not (has_case or has_calibration)


def parse_price(price_tag) -> float | None:
    if price_tag is None:
        return None
    text = price_tag.get_text(strip=True)
    # strip currency symbols, commas, etc, keep digits and dot
    cleaned = re.sub(r"[^\d.]", "", text)
    return float(cleaned) if cleaned else None


def parse_products(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    items = soup.select(".product-item-wapper")

    products = []
    for item in items:
        # Two <a class="woocommerce-LoopProduct-link"> exist per item: one
        # wraps the thumbnail (no text), the other wraps the product name.
        # Pick the first one that actually has visible text.
        name_tag = None
        for candidate in item.select("a.woocommerce-LoopProduct-link"):
            if candidate.get_text(strip=True):
                name_tag = candidate
                break
        if name_tag is None:
            continue  # not a real product block

        name = name_tag.get_text(strip=True)
        url = name_tag.get("href", "").strip()

        price_tag = item.select_one(".woocommerce-Price-amount")
        price = parse_price(price_tag)

        # SKU is plain text right after the price, formatted "SKU: XXXX"
        span = item.select_one("span[style*='font-size']")
        sku = None
        if span is not None:
            sku_match = re.search(r"SKU:\s*([\w-]+)", span.get_text(" ", strip=True))
            if sku_match:
                sku = sku_match.group(1)

        desc_tag = item.find("p")
        description = desc_tag.get_text(strip=True) if desc_tag else ""

        img_tag = item.select_one("img")
        image_url = img_tag.get("src") if img_tag else None

        is_sdr = is_sdr_by_name(name)

        products.append({
            "name": name,
            "url": url,
            "price_usd": price,
            "sku": sku,
            "description": description,
            "image_url": image_url,
            "is_sdr": is_sdr,
        })

    return products


def main():
    if len(sys.argv) != 3:
        print("Usage: uv run nuand_shop_to_json.py input.html output.json")
        sys.exit(1)

    input_path, output_path = sys.argv[1], sys.argv[2]

    with open(input_path, "r", encoding="utf-8") as f:
        html = f.read()

    all_products = parse_products(html)
    sdr_only = [p for p in all_products if p["is_sdr"]]

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(sdr_only, f, indent=2, ensure_ascii=False)

    print(f"Found {len(all_products)} products total, {len(sdr_only)} classified as SDR.")
    print(f"Wrote SDR-only list to {output_path}")


if __name__ == "__main__":
    main()
