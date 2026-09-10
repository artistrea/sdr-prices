"""Batch-apply review corrections in the same storage format review.py
uses: per-vendor overrides.json + review_log.json sign-offs.

Feed it a JSON doc on stdin or as a file arg:

    {
      "crowdsupply": {
        "LimeSDR XTRX": {
          "_corrected": {"interface": "PCIe 2.0 x2", "sample_rate": 122.88},
          "_reverted": ["datasheet_url"]
        },
        "uSDR": { "_corrected": {}, "_note": "reviewed, all fields already correct" }
      }
    }

Every model listed gets a review_log sign-off dated today. `_corrected`
values are written to that vendor's overrides.json; `_reverted` names
keys to drop from it. Writes are atomic and per-model, so a crash leaves
a consistent partial result.
"""

import json
import os
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).parent
VENDORS = ROOT / "vendors"
REVIEW_LOG = ROOT / "review_log.json"

SOURCE_TO_VENDOR = {
    "crowdsupply": "crowdsupply",
    "ni-ettus": "ni-ettus",
    "nuand": "nuand",
    "gnu-radio-wiki": "gnu-radio-hw",
    "antsdr-comparison": "gnu-radio-hw",
}


def load(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def write_atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
                   encoding="utf-8")
    os.replace(tmp, path)


def main():
    raw = Path(sys.argv[1]).read_text() if len(sys.argv) > 1 else sys.stdin.read()
    doc = json.loads(raw)
    log = load(REVIEW_LOG, {})
    today = date.today().isoformat()
    n_fields = n_models = 0

    for source, models in doc.items():
        vpath = VENDORS / SOURCE_TO_VENDOR[source] / "overrides.json"
        ov = load(vpath, {})
        for model, spec in models.items():
            corrected = spec.get("_corrected", {})
            reverted = spec.get("_reverted", [])
            for k, v in corrected.items():
                ov.setdefault(model, {})[k] = v
                n_fields += 1
            for k in reverted:
                if k in ov.get(model, {}):
                    del ov[model][k]
            if model in ov and not ov[model]:
                del ov[model]
            write_atomic(vpath, ov)

            prev = log.get(source, {}).get(model, {})
            merged = sorted(set(prev.get("corrected", [])) |
                            set(corrected) | set(reverted))
            entry = {"at": today, "corrected": merged}
            if spec.get("_note"):
                entry["note"] = spec["_note"]
            log.setdefault(source, {})[model] = entry
            write_atomic(REVIEW_LOG, log)
            n_models += 1
            print(f"  {source} / {model}: "
                  f"{len(corrected)} set, {len(reverted)} reverted")

    print(f"\n{n_models} model(s) signed off, {n_fields} field(s) written.")


if __name__ == "__main__":
    main()
