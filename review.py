"""Walk the dataset one device at a time, eyeball every field, and correct
whatever is wrong. Each correction is written into the owning
vendors/<x>/overrides.json *immediately*, and each device you sign off is
recorded in review_log.json, so the pass is fully resumable - stop with
`q` (or Ctrl-C) and re-run to carry on where you left off.

This supersedes fill_links.py; `--missing purchase_url,datasheet_url`
reproduces its "only show rows lacking a link" behaviour.

Run:  uv run review.py [--source SRC] [--only SUBSTR] [--missing F,F]
                       [--include-reviewed]
Then: uv run aggregate.py
"""

import argparse
import json
import os
import sys
from dataclasses import fields as dc_fields
from datetime import date
from pathlib import Path

from sdr_prices import SDRInfoSchema
from normalize import group_key

ROOT = Path(__file__).parent
SRC = ROOT / "sdrs.json"
VENDORS = ROOT / "vendors"
REVIEW_LOG = ROOT / "review_log.json"

# sdrs.json `source` -> vendors/<dir> whose overrides.json feeds that model
SOURCE_TO_VENDOR = {
    "crowdsupply": "crowdsupply",
    "ni-ettus": "ni-ettus",
    "nuand": "nuand",
    "gnu-radio-wiki": "gnu-radio-hw",
    "antsdr-comparison": "gnu-radio-hw",
}

# every schema field except the ones that identify the row / hold sub-dicts
EDITABLE = [f.name for f in dc_fields(SDRInfoSchema)
            if f.name not in ("model", "source", "extra")]

_MISSING = object()   # "no value" / "cancel"
_REVERT = object()    # "drop the override, fall back to the source value"


def load_json(path: Path, default):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def write_json_atomic(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(
        json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    os.replace(tmp, path)


class OverrideStore:
    """Per-vendor overrides.json, loaded on demand, rewritten on every
    change so an interrupted run loses nothing. Only the keys touched here
    are altered; anything else in the file is preserved."""

    def __init__(self):
        self._cache: dict[Path, dict] = {}

    def path_for(self, source: str) -> Path:
        return VENDORS / SOURCE_TO_VENDOR[source] / "overrides.json"

    def _data(self, source: str) -> dict:
        path = self.path_for(source)
        if path not in self._cache:
            self._cache[path] = load_json(path, {}) or {}
        return self._cache[path]

    def value(self, source: str, model: str, field: str):
        """Return the override value for the field, or _MISSING."""
        return self._data(source).get(model, {}).get(field, _MISSING)

    def set(self, source: str, model: str, field: str, value) -> None:
        data = self._data(source)
        data.setdefault(model, {})[field] = value
        write_json_atomic(self.path_for(source), data)

    def unset(self, source: str, model: str, field: str) -> None:
        entry = self._data(source).get(model)
        if entry and field in entry:
            del entry[field]
            if not entry:
                del self._data(source)[model]
            write_json_atomic(self.path_for(source), self._data(source))


class ReviewLog:
    def __init__(self):
        self._data = load_json(REVIEW_LOG, {}) or {}

    def is_done(self, source: str, model: str) -> bool:
        return model in self._data.get(source, {})

    def sign_off(self, source: str, model: str, corrected: list[str]) -> None:
        prev = self._data.get(source, {}).get(model, {})
        merged = sorted(set(prev.get("corrected", [])) | set(corrected))
        self._data.setdefault(source, {})[model] = {
            "at": date.today().isoformat(),
            "corrected": merged,
        }
        write_json_atomic(REVIEW_LOG, self._data)


def fmt(v) -> str:
    if isinstance(v, str):
        return v if v != "" else '""'
    return json.dumps(v, ensure_ascii=False)


def parse_value(text: str):
    """`-` -> revert, blank -> cancel, otherwise JSON if it parses
    (so 750, true, null, \"x\" work), else the literal string."""
    if text == "":
        return _MISSING  # cancel
    if text == "-":
        return _REVERT
    try:
        return json.loads(text)
    except ValueError:
        return text


def effective(row: dict, store: OverrideStore, source: str, model: str, field: str):
    """(shown value, is_overridden, raw source value)."""
    raw = row.get(field)
    ov = store.value(source, model, field)
    if ov is _MISSING:
        return raw, False, raw
    return ov, True, raw


def render(idx: int, total: int, row: dict, store, log) -> None:
    source, model = row["source"], row["model"]
    tag = "  [signed off earlier]" if log.is_done(source, model) else ""
    print(f"\n=== [{idx + 1}/{total}] {model}  "
          f"({row.get('manufacturer') or '?'} via {source}){tag} ===")
    for n, field in enumerate(EDITABLE, 1):
        val, overridden, raw = effective(row, store, source, model, field)
        mark = "*" if overridden else " "
        line = f" {mark}{n:>2}  {field:<24} {fmt(val)}"
        if overridden:
            line += f"    (source had: {fmt(raw)})"
        print(line)
    if row.get("extra"):
        print(f"     extra (read-only): {json.dumps(row['extra'], ensure_ascii=False)}")
    print("  #=correct field   a=sign off   Enter=skip for now   "
          "b=back   q=save & quit")


def edit_field(row, store, source, model, field, corrected: set) -> None:
    val, overridden, raw = effective(row, store, source, model, field)
    print(f"\n  {field}  =  {fmt(val)}"
          + (f"   (source had: {fmt(raw)})" if overridden else ""))
    print("  new value: JSON (750  true  null  \"txt\") or plain text; "
          "`-` reverts to source, blank cancels")
    try:
        raw_in = input("  value> ").strip()
    except EOFError:
        return
    parsed = parse_value(raw_in)
    if parsed is _MISSING:
        print("  (cancelled)")
        return
    if parsed is _REVERT:
        store.unset(source, model, field)
        corrected.discard(field)
        print(f"  reverted {field} -> source value {fmt(raw)}")
        return
    store.set(source, model, field, parsed)
    corrected.add(field)
    print(f"  set {field} = {fmt(parsed)}   ->   "
          f"{store.path_for(source).relative_to(ROOT)}")


def build_worklist(rows, log, args):
    missing = [m.strip() for m in args.missing.split(",")] if args.missing else None
    out = []
    for row in rows:
        source, model = row.get("source"), row.get("model")
        if source not in SOURCE_TO_VENDOR or not model:
            continue
        if args.source and source != args.source:
            continue
        if args.only and args.only.lower() not in model.lower():
            continue
        if not args.include_reviewed and log.is_done(source, model):
            continue
        if missing and not any(not row.get(f) for f in missing):
            continue
        out.append(row)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", choices=sorted(set(SOURCE_TO_VENDOR)),
                    help="only rows from this sdrs.json source")
    ap.add_argument("--only", help="case-insensitive substring filter on model")
    ap.add_argument("--missing", metavar="F,F",
                    help="only devices missing one of these fields")
    ap.add_argument("--include-reviewed", action="store_true",
                    help="also revisit devices already signed off")
    args = ap.parse_args()

    rows = load_json(SRC, None)
    if not isinstance(rows, list):
        sys.exit(f"{SRC} missing or not a list - run: uv run aggregate.py")

    store, log = OverrideStore(), ReviewLog()
    work = build_worklist(rows, log, args)
    if not work:
        print("Nothing to review with those filters.")
        return

    print(f"{len(work)} device(s) queued.")
    i = 0
    corrected_here: set[str] = set()
    while 0 <= i < len(work):
        row = work[i]
        source, model = row["source"], row["model"]
        render(i, len(work), row, store, log)
        try:
            cmd = input("> ").strip()
        except EOFError:
            break

        if cmd == "q":
            break
        if cmd == "b":
            i = max(0, i - 1)
            corrected_here = set()
            continue
        if cmd == "":
            i += 1
            corrected_here = set()
            continue
        if cmd == "a":
            log.sign_off(source, model, sorted(corrected_here))
            print(f"  signed off {model}"
                  + (f" (corrected: {', '.join(sorted(corrected_here))})"
                     if corrected_here else ""))
            i += 1
            corrected_here = set()
            continue
        if cmd.isdigit() and 1 <= int(cmd) <= len(EDITABLE):
            edit_field(row, store, source, model, EDITABLE[int(cmd) - 1],
                       corrected_here)
            continue
        print("  ? unrecognised - enter a field number, a, b, Enter or q")

    print("\nStopped. Re-run to continue, then: uv run aggregate.py")


if __name__ == "__main__":
    main()
