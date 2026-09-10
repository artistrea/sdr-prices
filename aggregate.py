"""Aggregate every vendor's ``output*.json`` into one normalized dataset.

For each ``vendors/<x>/`` that has a ``to_sdr_info_schema.py``, this loads
that module, runs its ``to_sdr_info_schema(record)`` over every record in
the folder's ``output*.json`` files, drops the ``None`` results (non-SDR
rows a converter chose to reject) and exact duplicates, and writes the
combined list to ``sdrs.json`` at the repo root.

Usage:
    uv run aggregate.py
"""

import importlib.util
import json
import sys
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).parent.resolve()
VENDORS_DIR = ROOT / "vendors"
OUTPUT = ROOT / "sdrs.json"


def load_converter(path: Path):
    """Import ``to_sdr_info_schema.py`` from an arbitrary path and return
    its ``to_sdr_info_schema`` callable."""
    module_name = f"vendor_converter__{path.parent.name}".replace("-", "_")
    spec = importlib.util.spec_from_file_location(module_name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module.to_sdr_info_schema


def main() -> None:
    records = []
    per_source: dict[str, int] = {}
    dropped_non_sdr = 0
    dropped_duplicate = 0
    seen: set[tuple] = set()

    for converter_path in sorted(VENDORS_DIR.glob("*/to_sdr_info_schema.py")):
        json_files = sorted(converter_path.parent.glob("output*.json"))
        if not json_files:
            continue

        convert = load_converter(converter_path)

        for json_file in json_files:
            raw_records = json.loads(json_file.read_text(encoding="utf-8"))
            for raw in raw_records:
                sdr = convert(raw)
                if sdr is None:
                    dropped_non_sdr += 1
                    continue

                key = (
                    (sdr.source or "").lower(),
                    (sdr.manufacturer or "").lower(),
                    sdr.model.lower(),
                )
                if key in seen:
                    dropped_duplicate += 1
                    continue
                seen.add(key)

                records.append(sdr)
                per_source[sdr.source or "?"] = per_source.get(sdr.source or "?", 0) + 1

    OUTPUT.write_text(
        json.dumps([asdict(s) for s in records], indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print(f"Wrote {len(records)} SDRs to {OUTPUT.relative_to(ROOT)}")
    for source, count in sorted(per_source.items()):
        print(f"  {source:20} {count}")
    print(
        f"Dropped {dropped_non_sdr} non-SDR record(s), "
        f"{dropped_duplicate} duplicate(s)."
    )


if __name__ == "__main__":
    main()
