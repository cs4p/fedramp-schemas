#!/usr/bin/env python3
"""
Transform FedRAMP Security Controls Baseline Excel → RV5.documentation.schema.json data.

Source sheets read:
  High Baseline      → system class "a"
  Moderate Baseline  → system class "b"
  Low Baseline       → system class "c"
  LI-SaaS Baseline   → system class "d"

Usage:
    python transform_baseline.py [xlsx_path] [-o output_path]

Defaults:
    xlsx_path:   FedRAMP_Security_Controls_Baseline_Update_For_CR-26.xlsx
    output_path: RV5.documentation.json
"""

import argparse
import json
import re
import sys

try:
    import openpyxl
except ImportError:
    print("Missing dependency: pip install openpyxl", file=sys.stderr)
    sys.exit(1)

# --------------------------------------------------------------------------- #
# Constants
# --------------------------------------------------------------------------- #

BASELINE_TO_CLASS: dict[str, str] = {
    "High Baseline":     "d",
    "Moderate Baseline": "c",
    "Low Baseline":      "b",
    "LI-SaaS Baseline":  "a",
}

CLASSES = ["a", "b", "c", "d"]

# Families recognised by the schema's patternProperties.
VALID_FAMILIES = frozenset(
    "AC AT AU CA CM CP IA IR MA MP PE PL PS RA SA SC SI SR".split()
)

# Column indices (0-based) for High / Moderate / Low sheets.
_COL_ID     = 2   # NIST control ID  e.g. "AC-1", "AC-2 (1)"
_COL_PARAMS = 6   # FedRAMP assignment / selection parameters
_COL_GUIDE  = 7   # Additional FedRAMP requirements and guidance

# Sentinel for empty guidance cells that contain the literal string "None".
_NONE_STRINGS = {"none", "none.", " ", ""}

# --------------------------------------------------------------------------- #
# ID normalisation
# --------------------------------------------------------------------------- #

def _normalize_nist_id(raw: str) -> str | None:
    """
    Convert a NIST control ID to the zero-padded form required by the schema.

    "AC-1"      → "AC-01"
    "AC-2 (1)"  → "AC-02 (01)"
    Returns None for anything that doesn't match the pattern.
    """
    if not raw:
        return None
    raw = raw.strip()
    m = re.match(r"^([A-Z]{2})-(\d+)(?:\s*\((\d+)\))?$", raw)
    if not m:
        return None
    family, num, sub = m.group(1), int(m.group(2)), m.group(3)
    result = f"{family}-{num:02d}"
    if sub is not None:
        result += f" ({int(sub):02d})"
    return result


def _build_schema_keys(nist_id: str) -> tuple[str, str] | tuple[None, None]:
    """
    Build (ctl_key, rv5_key) from a normalised NIST ID like "AC-02" or "AC-02 (01)".

    Only families listed in VALID_FAMILIES are accepted (schema constraint).
    Returns (None, None) for unrecognised IDs.
    """
    m = re.match(r"^([A-Z]{2})-(\d{2})(?:\s*\((\d{2})\))?$", nist_id)
    if not m:
        return None, None
    family, num, sub = m.group(1), m.group(2), m.group(3)
    if family not in VALID_FAMILIES:
        return None, None
    rv5_ctrl = f"{family}{num}"
    if sub:
        rv5_ctrl += f"({sub})"
    return f"CTL-{family}", f"CTL-{family}-{rv5_ctrl}"


# --------------------------------------------------------------------------- #
# Parameter parsing
# --------------------------------------------------------------------------- #

def _parse_params(text: str) -> list[dict]:
    """
    Parse the FedRAMP assignment / selection parameter cell into a list of
    {"id": str, "value": str} dicts conforming to the Param schema type.

    The cell contains one parameter per line, e.g.
        AC-1 (c) (1) [at least annually]
        AC-1 (c) (2) [at least annually] [significant changes]
        AC-2 (2) [Selection: disables]
        [Assignment: no more than 24 hours from last use]

    Lines that begin with "[" (no control prefix) are treated as stand-alone
    params; their id is "orphan-N" for sequential N.
    """
    if not text or not text.strip():
        return []

    results: list[dict] = []
    orphan_n = 0

    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue

        # Locate the first '[' — everything before it is the specifier prefix.
        bracket_pos = line.find("[")
        if bracket_pos == -1:
            continue  # no bracketed value on this line

        if bracket_pos == 0:
            # Line begins with '[': orphan value (continuation or standalone).
            orphan_n += 1
            values = re.findall(r"\[([^\]]+)\]", line)
            value = ", ".join(v.strip() for v in values)
            results.append({"id": f"orphan-{orphan_n}", "value": value})
            continue

        prefix = line[:bracket_pos].strip()

        # Strip the leading control reference, e.g. "AC-2 (3)" or "AC-2 (13)".
        prefix = re.sub(r"^[A-Z]{2}-\d+(?:\s*\(\d+\))?\s*", "", prefix).strip()

        # Normalise what remains into a param ID.
        #   "(b)"       → "b"
        #   "(c) (1)"   → "c.1"
        #   "-1"        → "1"   (e.g. "AC-2 (13)-1")
        #   ""          → "a"   (control-level, no sub-part)
        parenthetical = re.findall(r"\((\w+)\)", prefix)
        if parenthetical:
            param_id = ".".join(parenthetical)
        elif prefix:
            param_id = re.sub(r"^-", "", prefix) or "a"
        else:
            param_id = "a"

        values = re.findall(r"\[([^\]]+)\]", line)
        if values:
            value = ", ".join(v.strip() for v in values)
            results.append({"id": param_id, "value": value})

    return results


# --------------------------------------------------------------------------- #
# Sheet readers
# --------------------------------------------------------------------------- #

def _read_standard_baseline(ws) -> dict[str, dict]:
    """
    Read a High / Moderate / Low baseline sheet.

    Returns { normalised_nist_id → {"params": [...], "guidance": str | None} }.
    The first two rows are a title row and a header row — both are skipped.
    Reading stops after 10 consecutive empty ID cells (handles xlsx max-row bloat).
    """
    controls: dict[str, dict] = {}
    empty_streak = 0

    for row_idx, row in enumerate(ws.iter_rows(values_only=True)):
        if row_idx < 2:
            continue  # skip title + header

        raw_id = row[_COL_ID] if len(row) > _COL_ID else None

        if not raw_id or not str(raw_id).strip():
            empty_streak += 1
            if empty_streak >= 10:
                break
            continue
        empty_streak = 0

        nist_id = _normalize_nist_id(str(raw_id))
        if not nist_id:
            continue

        params_raw  = str(row[_COL_PARAMS]).strip() if len(row) > _COL_PARAMS and row[_COL_PARAMS] else ""
        guidance_raw = str(row[_COL_GUIDE]).strip()  if len(row) > _COL_GUIDE  and row[_COL_GUIDE]  else ""

        # Treat the literal string "None" as absent guidance.
        guidance = guidance_raw if guidance_raw.lower() not in _NONE_STRINGS else None

        controls[nist_id] = {
            "params":   _parse_params(params_raw),
            "guidance": guidance,
        }

    return controls


def _read_lisaas_baseline(ws) -> dict[str, dict]:
    """
    Read the LI-SaaS Baseline sheet (different layout, no params / guidance columns).

    Returns { normalised_nist_id → {"params": [], "guidance": None} }.
    """
    controls: dict[str, dict] = {}
    header_seen = False

    for row in ws.iter_rows(values_only=True):
        if not header_seen:
            if len(row) > 1 and row[1] == "Control ID":
                header_seen = True
            continue

        raw_id = row[1] if len(row) > 1 else None
        if not raw_id:
            if not any(c for c in row if c):
                break
            continue

        nist_id = _normalize_nist_id(str(raw_id))
        if nist_id:
            controls[nist_id] = {"params": [], "guidance": None}

    return controls


# --------------------------------------------------------------------------- #
# Output construction
# --------------------------------------------------------------------------- #

def _guidance_obj(data: dict) -> dict:
    """Build a FedrampGuidance object from a baseline data dict."""
    obj: dict = {}
    if data.get("guidance"):
        obj["fedramp_guidance"] = data["guidance"]
    if data.get("params"):
        obj["params"] = data["params"]
    return obj


def _same(a: dict, b: dict) -> bool:
    return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def _build_control_entry(
    nist_id: str,
    per_class: dict[str, dict | None],
) -> dict:
    """
    Build the control object conforming to the schema's oneOf constraint:

    Branch 1 — "Direct guidance" (uniform across classes):
        requires { nist_ctrl_id, all_classes, required_for }

    Branch 2 — "Class-specific guidance" (differs by class):
        requires { nist_ctrl_id, varies_by_class }
    """
    entry: dict = {"nist_ctrl_id": nist_id}

    # Build per-class guidance objects for classes that have the control.
    guidance_by_class: dict[str, dict] = {
        cls: _guidance_obj(data)
        for cls, data in per_class.items()
        if data is not None
    }

    present = list(guidance_by_class.values())
    use_varies = len(present) > 1 and any(
        not _same(g, present[0]) for g in present[1:]
    )

    if use_varies:
        entry["varies_by_class"] = guidance_by_class
    else:
        first_cls = next((c for c in CLASSES if c in guidance_by_class), None)
        entry["all_classes"] = guidance_by_class[first_cls] if first_cls else {}
        entry["required_for"] = {cls: per_class[cls] is not None for cls in CLASSES}

    return entry


# --------------------------------------------------------------------------- #
# Main transform
# --------------------------------------------------------------------------- #

def transform(xlsx_path: str, output_path: str) -> None:
    wb = openpyxl.load_workbook(xlsx_path, read_only=True, data_only=True)

    # Read each baseline sheet.
    baseline: dict[str, dict] = {}
    for sheet_name, cls in BASELINE_TO_CLASS.items():
        if sheet_name not in wb.sheetnames:
            print(f"Warning: sheet '{sheet_name}' not found — class '{cls}' will be empty.", file=sys.stderr)
            baseline[cls] = {}
            continue
        ws = wb[sheet_name]
        reader = _read_lisaas_baseline if sheet_name == "LI-SaaS Baseline" else _read_standard_baseline
        baseline[cls] = reader(ws)
        print(f"  {sheet_name}: {len(baseline[cls])} controls (class {cls})", file=sys.stderr)

    # Union of all control IDs across all baselines.
    all_ids: set[str] = set()
    for cls_data in baseline.values():
        all_ids.update(cls_data.keys())

    output: dict = {"CTL": {}}
    skipped = 0

    for nist_id in sorted(all_ids):
        ctl_key, rv5_key = _build_schema_keys(nist_id)
        if not ctl_key:
            print(f"  Warning: no schema key for '{nist_id}' — skipped.", file=sys.stderr)
            skipped += 1
            continue

        per_class: dict[str, dict | None] = {
            cls: baseline[cls].get(nist_id) for cls in CLASSES
        }

        entry = _build_control_entry(nist_id, per_class)

        # Skip controls with no guidance and no params in any class.
        if "varies_by_class" in entry:
            has_content = any(
                g.get("fedramp_guidance") or g.get("params")
                for g in entry["varies_by_class"].values()
            )
        else:
            g = entry.get("all_classes", {})
            has_content = bool(g.get("fedramp_guidance") or g.get("params"))
        if not has_content:
            skipped += 1
            continue

        output["CTL"].setdefault(ctl_key, {})[rv5_key] = entry

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    written = len(all_ids) - skipped
    families = len(output["CTL"])
    print(f"\nWrote {written} controls across {families} families → '{output_path}'", file=sys.stderr)
    if skipped:
        print(f"Skipped {skipped} controls with no guidance or params.", file=sys.stderr)


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Transform FedRAMP Security Controls Baseline Excel → RV5 JSON schema data"
    )
    parser.add_argument(
        "xlsx",
        nargs="?",
        default="FedRAMP_Security_Controls_Baseline_Update_For_CR-26.xlsx",
        help="Path to the FedRAMP baseline Excel file (default: %(default)s)",
    )
    parser.add_argument(
        "-o", "--output",
        default="RV5.documentation.json",
        help="Output JSON file path (default: %(default)s)",
    )
    args = parser.parse_args()
    transform(args.xlsx, args.output)
