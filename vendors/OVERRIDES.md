# Manual overrides — how to fill the gaps

Tiers 1 and 2 (re-scraping the saved HTML, then mirroring each detail page)
get most fields. What's left is data that simply isn't on any page we can
scrape: NI list prices, product/datasheet links absent from a comparison
table, and specs of pre-release boards. Those go in a hand-maintained
`overrides.json` per vendor.

## Mechanism

Each `vendors/<x>/to_sdr_info_schema.py` loads `vendors/<x>/overrides.json`
(if it exists) and applies it as the **last** step, keyed by the exact
`model` string that ends up in `sdrs.json`.

```json
{
  "USRP B210": {
    "price_usd_min": 2117,
    "price_usd_max": 2117,
    "datasheet_url": "https://kb.ettus.com/B200/B210/B200mini/B205mini"
  },
  "New Horizons": {
    "purchase_url": "https://…",
    "datasheet_url": "https://…"
  }
}
```

- An override value **wins** over whatever the converter produced, so only
  list a field when the scraped value is missing or wrong.
- It also settles cross-source conflicts. `normalize.py` treats **any**
  disagreement between sources on any field as a hard error. To accept a
  specific disagreement, add an override for that field on that model: the
  override value is used and the disagreement drops to a warning recorded
  in the merged entry's `extra.merge_warnings`. Put it in whichever vendor
  folder feeds the model (either works — the key is the model name).
- Valid field names: `rf_frequency_range` (string), `freq_min_hz`,
  `freq_max_hz` (numbers, Hz), `price_usd_min`, `price_usd_max` (numbers,
  USD), `purchase_url`, `datasheet_url`, `image_url` (strings). Any schema
  field works; `extra` is merged, not replaced. Unknown keys are ignored.
- `vendors/gnu-radio-hw/overrides.json` serves **both** datasets in that
  folder (wiki + AntSDR comparison). One JSON object, keys don't collide.
- After editing, run `uv run aggregate.py` from the repo root.

## Reviewing / correcting fields interactively

`uv run review.py` walks the dataset one device at a time and prints
**every** field with its current value (overridden values flagged `*`,
with the pre-override source value shown). At each device:

- a **field number** opens an editor for that field. The new value is
  parsed as JSON when it can be (`750`, `true`, `null`, `"txt"`),
  otherwise kept as a literal string; `-` drops the override and reverts
  to the scraped value; blank cancels.
- `a` signs the device off (logged in `review_log.json`), `Enter` skips
  it for now, `b` steps back, `q` saves and quits.

Every edit is written into the owning `vendors/<x>/overrides.json`
immediately and only the touched keys are changed, so the pass is fully
resumable - stop any time and re-run. Signed-off devices are skipped on
re-run unless `--include-reviewed`.

Filters: `--source SRC`, `--only SUBSTR`, and `--missing purchase_url,
datasheet_url` to visit only devices lacking one of those fields. Run
`uv run aggregate.py` afterwards.

## Regenerating the gap list

```
uv run python -c "import json; d=json.load(open('sdrs.json')); F=['rf_frequency_range','price_usd_min','purchase_url','datasheet_url']; [print(r['source'], '|', r['model'], '| missing:', ', '.join(f for f in F if not r.get(f))) for r in d if any(not r.get(f) for f in F)]"
```

## Current gaps (2026-09-08)

| source | model | missing |
|---|---|---|
| crowdsupply | LimeSDR XTRX | freq |
| crowdsupply | LimeSDR Micro | freq, datasheet |
| crowdsupply | Dragon Labs CR-8 | freq, price, datasheet |
| crowdsupply | AntSDR T510 AI | freq, price, datasheet |
| crowdsupply | Integrive-100 | datasheet |
| crowdsupply | PYNQSDR Hat | freq, price, datasheet |
| crowdsupply | sSDR | freq, price |
| crowdsupply | DeepRad | freq |
| crowdsupply | LimeNET Micro 2.0 Developer Edition | freq |
| ni-ettus | all 15 USRPs | price |
| ni-ettus | USRP B200 / B200mini-i / B205mini-i / B210 | + datasheet |
| ni-ettus | USRP-2974 | + freq |
| gnu-radio-wiki | all 13 rows | purchase, datasheet |
| antsdr-comparison | all 7 rows | price, purchase, datasheet |

`antsdr-comparison` and several `gnu-radio-wiki` rows are the same devices
covered better by other sources — you may prefer to leave them null rather
than override. Fill them only if you want each source self-contained.

---

# Chatbot prompts

Paste each block into an LLM with web access. **Model keys in the output
must match the "model" column above verbatim.** Save the JSON to the file
named in each heading, then `uv run aggregate.py`.

## 1 → `vendors/crowdsupply/overrides.json`

```
I'm building a dataset of software-defined radios. Every product below is sold on Crowd Supply. For each, find what's marked "need":

- LimeSDR XTRX (creator: lime-micro) — need: frequency range
- LimeSDR Micro (lime-micro) — need: frequency range, datasheet
- Dragon Labs CR-8 (dragon-labs) — need: frequency range, price, datasheet
- AntSDR T510 AI (microphase-technology) — need: frequency range, price, datasheet
- Integrive-100 (htwave) — need: datasheet
- PYNQSDR Hat (xtal-hart-tech) — need: frequency range, price, datasheet
- sSDR (wavelet-lab) — need: frequency range, price
- DeepRad (deepsea-developments) — need: frequency range
- LimeNET Micro 2.0 Developer Edition (lime-micro) — need: frequency range

Rules:
- Only report a value you can source from an official page (vendor site, Crowd Supply project page, GitHub, readthedocs, a PDF). Cite the URL for each value.
- If a product is pre-release with no announced price/spec, return null for that field — do not guess.
- Frequency range as a human string like "70 MHz - 6 GHz" AND as freq_min_hz / freq_max_hz integers.
- datasheet_url = a spec sheet or official documentation page, NOT the Crowd Supply page.
- Prices in USD as plain numbers; if a range, set price_usd_min and price_usd_max, else set both equal.

Output one JSON object, keyed by the exact product names above, each value an object using only these keys: rf_frequency_range, freq_min_hz, freq_max_hz, price_usd_min, price_usd_max, datasheet_url. Omit keys you couldn't fill. Example:

{
  "LimeSDR XTRX": { "rf_frequency_range": "30 MHz - 3.8 GHz", "freq_min_hz": 30000000, "freq_max_hz": 3800000000 },
  "Dragon Labs CR-8": { "rf_frequency_range": "…", "freq_min_hz": 0, "freq_max_hz": 0, "price_usd_min": 0, "price_usd_max": 0, "datasheet_url": "https://…" }
}
```

## 2 → `vendors/ni-ettus/overrides.json`

```
I need current typical prices in USD for these National Instruments / Ettus Research USRP software-defined radios. NI does not publish prices, so use the Ettus Research store (ettus.com), known distributor/list prices, or well-sourced street prices.

- Ettus USRP X440
- Ettus USRP X420
- Ettus USRP X410
- USRP B200
- USRP B200mini-i
- USRP B205mini-i
- USRP B206mini-i
- USRP B210
- USRP-2900
- USRP-2901
- USRP-2944
- USRP-2945
- USRP-2954
- USRP-2955
- USRP-2974

Also provide:
- datasheet_url for USRP B200, USRP B200mini-i, USRP B205mini-i, USRP B210 (Ettus knowledge base / spec sheet).
- rf_frequency_range (human string + freq_min_hz + freq_max_hz) for USRP-2974.

Rules: return null for any price you can't source confidently — do NOT guess. Cite the source URL for every value. If a price is a range across configurations, give price_usd_min and price_usd_max, otherwise set both equal.

Output one JSON object keyed by the exact names above, values using only: price_usd_min, price_usd_max, datasheet_url, rf_frequency_range, freq_min_hz, freq_max_hz. Example:

{ "USRP B210": { "price_usd_min": 2117, "price_usd_max": 2117, "datasheet_url": "https://kb.ettus.com/…" } }
```

## 3 + 4 → `vendors/gnu-radio-hw/overrides.json` (one merged file)

### 3. gnu-radio wiki rows

```
For each SDR below (names from the GNU Radio "Summary of Features for Some SDRs" wiki table), give me a "where to buy" URL (manufacturer store or main product page) and a datasheet / specifications URL.

- XTRX CS            (Fairwaves XTRX, CS variant)
- XTRX Pro           (Fairwaves XTRX, Pro variant)
- USRP B2x0          (Ettus USRP B200 / B210 family)
- bladeRF            (Nuand bladeRF x40 / x115)
- bladeRF Micro 2.0  (Nuand bladeRF 2.0 micro)
- LimeSDR
- LimeSDR Mini
- Red Pitaya SDRlab122-16
- RTL-SDR R820T2     (generic RTL-SDR dongle, R820T2 tuner — e.g. rtl-sdr.com blog v4)
- RTL-SDR E4000      (generic RTL-SDR dongle, E4000 tuner)
- ADALM-Pluto        (Analog Devices ADALM-PLUTO)
- New Horizons       (Epiq Solutions "New Horizons" — confirm the maker; return null if unsure)
- Hack RF One        (Great Scott Gadgets HackRF One)

Rules: real, currently-resolving URLs only, on manufacturer domains where possible. null if you can't verify. Cite each URL.

Output one JSON object keyed by the exact names above, each value an object with purchase_url and/or datasheet_url. Example:

{ "ADALM-Pluto": { "purchase_url": "https://www.analog.com/en/products/adalm-pluto.html", "datasheet_url": "https://www.analog.com/media/en/technical-documentation/data-sheets/ADALM-PLUTO.pdf" } }
```

### 4. AntSDR comparison rows

```
These SDR names come from a comparison table. For each, give purchase_url (manufacturer or store), datasheet_url (spec sheet or official docs), and current price in USD.

- AntSDR E200 AD9363  (MicroPhase AntSDR E200, AD9363 variant)
- AntSDR E200 AD9361  (MicroPhase AntSDR E200, AD9361 variant)
- RTL-SDR             (generic RTL-SDR v3/v4 dongle)
- PlutoSDR            (Analog Devices ADALM-PLUTO)
- Ettus B205mini      (Ettus USRP B205mini-i)
- LimeSDR mini 2.0
- HackRF One

Rules: null if unknown, no guessing, cite sources. Prices as plain USD numbers (price_usd_min / price_usd_max).

Output one JSON object keyed by the exact names above, values using only: price_usd_min, price_usd_max, purchase_url, datasheet_url.
```

> Merge the outputs of prompts 3 and 4 into a single JSON object before
> saving — they share the file but not any keys.

## 5. Verification pass (run after filling the files)

```
Below are JSON files of manually collected software-defined-radio data (price in USD, plus purchase and datasheet URLs). Check every entry:
- Does each URL look real and currently resolving? Flag anything that looks guessed, dead, or points at the wrong product.
- Is each price in a sane range for that class of SDR? Flag outliers.
- Are frequency ranges physically plausible and consistent (min < max, sane units)?
Return a list of suspected problems with a corrected value or "remove" for each.

<paste the contents of each overrides.json>
```
