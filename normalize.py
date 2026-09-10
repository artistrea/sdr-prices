"""Merge the per-source rows in sdrs.json into one entry per device
(grouped by normalised model name) and write sdrs.normalized.json.

Any field two sources disagree on is a hard error - unless one of the
CONFLICT_RULES below resolves it (e.g. an override pins the field, or the
disagreement is only with the low-trust gnu-radio-wiki source). Run:
uv run normalize.py
"""

import json
import re
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

SRC = Path(__file__).parent / "sdrs.json"
OUT = Path(__file__).parent / "sdrs.normalized.json"

# Low-trust source: transcribed by hand from the GNU Radio wiki, known to
# contain errors. Any conflict against another source is decided for the
# other source.
GNU_RADIO_SOURCE = "gnu-radio-wiki"


class ConflictError(Exception):
    pass


def group_key(model: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", model.lower())


def comparable(v):
    return re.sub(r"\s+", " ", v.strip().lower()) if isinstance(v, str) else v


@dataclass
class Conflict:
    """A single field on which the sources genuinely disagree."""

    field: str
    seen: dict          # source -> raw value (non-empty values only)
    members: list[dict]  # the rows being merged
    pinned: set          # fields pinned by an override


@dataclass
class Resolve:
    """A rule's decision: use ``value``, optionally emitting ``warning``."""

    value: object
    warning: Optional[str] = None


# --- conflict rules -------------------------------------------------------
# Each rule takes a Conflict and returns a Resolve to settle it, or None to
# defer to the next rule. If every rule defers, the conflict is a hard
# error. Order matters: earlier rules win.


def rule_pinned_override(c: Conflict) -> Optional[Resolve]:
    """An override in vendors/*/overrides.json pins the field's value."""
    if c.field not in c.pinned:
        return None
    value = next(m[c.field] for m in c.members
                 if c.field in m.get("extra", {}).get("overridden_fields", []))
    return Resolve(value, f"{c.field}: pinned {value!r}, sources differ {c.seen}")


def rule_gnu_radio_yields(c: Conflict) -> Optional[Resolve]:
    """A conflict involving gnu-radio-wiki is always decided for the other
    source(s) - provided those other sources agree among themselves."""
    if GNU_RADIO_SOURCE not in c.seen:
        return None
    others = {s: v for s, v in c.seen.items() if s != GNU_RADIO_SOURCE}
    if not others or len({comparable(v) for v in others.values()}) != 1:
        return None  # gnu-radio is the only source, or the others disagree too
    value = next(iter(others.values()))
    return Resolve(
        value,
        f"{c.field}: {GNU_RADIO_SOURCE} yields {c.seen[GNU_RADIO_SOURCE]!r} "
        f"to {value!r}",
    )


CONFLICT_RULES: list[Callable[[Conflict], Optional[Resolve]]] = [
    rule_pinned_override,
    rule_gnu_radio_yields,
]


def merge(members: list[dict]):
    out = dict(members[0])
    out["source"] = "+".join(sorted(m["source"] for m in members))
    out["extra"] = {}
    for m in members:  # earlier members win per key
        for k, v in m.get("extra", {}).items():
            out["extra"].setdefault(k, v)
    pinned = set(out["extra"].get("overridden_fields", []))

    warnings, conflicts = [], []
    for fld in sorted({k for m in members for k in m} - {"model", "source", "extra"}):
        seen = {m["source"]: m[fld] for m in members
                if m.get(fld) is not None and m.get(fld) != ""}
        if not seen:
            out[fld] = None
        elif len({comparable(v) for v in seen.values()}) == 1:
            out[fld] = next(iter(seen.values()))
        else:
            c = Conflict(fld, seen, members, pinned)
            for rule in CONFLICT_RULES:
                res = rule(c)
                if res is not None:
                    out[fld] = res.value
                    if res.warning:
                        warnings.append(res.warning)
                    break
            else:
                conflicts.append(f"{fld}: {seen}")
    return out, warnings, conflicts


def main() -> None:
    rows = json.loads(SRC.read_text(encoding="utf-8"))
    groups: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        groups[group_key(row["model"])].append(row)

    entries, errors = [], []
    for _, members in sorted(groups.items()):
        entry, warnings, conflicts = merge(members)
        for w in warnings:
            print(f"WARN [{entry['model']}] {w}", file=sys.stderr)
        errors += [f"[{entry['model']}] {c}" for c in conflicts]
        entries.append(entry)

    if errors:
        print(f"\n{len(errors)} conflict(s); pin the field in a vendors/*/overrides.json:",
              file=sys.stderr)
        for e in errors:
            print(f"  {e}", file=sys.stderr)
        raise ConflictError(f"{len(errors)} conflict(s) while normalizing")

    OUT.write_text(json.dumps(entries, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"{len(rows)} rows -> {len(entries)} entries ({OUT.name})")


if __name__ == "__main__":
    main()
