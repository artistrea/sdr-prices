"""Per-vendor manual overrides.

Each ``vendors/<x>/`` may hold an ``overrides.json`` mapping a model name
to a partial ``SDRInfoSchema`` - values that can't be scraped (NI list
prices, product/datasheet links absent from a comparison table, specs of
a discontinued board). The converter applies it as the very last step.

Shape::

    {
      "USRP B210": {
        "price_usd_min": 2117, "price_usd_max": 2117,
        "datasheet_url": "https://kb.ettus.com/B200/B210..."
      },
      "New Horizons": { "purchase_url": "https://...", "datasheet_url": "https://..." }
    }

An override value **wins** over whatever the converter produced, so only
list a field when the scraped value is missing or wrong. Unknown keys are
ignored. See vendors/OVERRIDES.md for how to populate the files.
"""

import json
from dataclasses import fields
from pathlib import Path


def load_overrides(path) -> dict:
    path = Path(path)
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def apply_overrides(schema, overrides: dict):
    """Overlay ``overrides[schema.model]`` onto ``schema`` in place and
    return it. The names of the fields actually set are recorded in
    ``schema.extra["overridden_fields"]`` so the cross-source normalizer
    can treat a disagreement on those as a warning rather than an error."""
    entry = overrides.get(schema.model)
    if not entry:
        return schema
    valid = {f.name for f in fields(schema)}
    applied = []
    for key, value in entry.items():
        if key == "extra" and isinstance(value, dict):
            schema.extra.update(value)
        elif key in valid:
            setattr(schema, key, value)
            applied.append(key)
    if applied:
        existing = schema.extra.get("overridden_fields", [])
        schema.extra["overridden_fields"] = sorted(set(existing) | set(applied))
    return schema
