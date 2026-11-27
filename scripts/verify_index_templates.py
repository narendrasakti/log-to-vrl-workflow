#!/usr/bin/env python3
"""Verify index templates under vrl-parsers/{vendor}/.

Referenced as MANDATORY by .ai/workflows/log-to-vrl.md Step 9 + Step 10 checklist.

Checks per vendor (concerns #45 / #100 / #140 / #166, index-template-guide.md rules 1/12/13/14/15):
  1. Both files exist: index-template-{vendor}.json + -composable.json
  2. DevTools header line is correct for each API shape
  3. Body after the header is valid JSON
  4. Envelope matches the endpoint (legacy: top-level settings/mappings; composable: template.*)
  5. Mapping bodies of the two files are IDENTICAL
  6. date_detection == false
  7. No index.default_pipeline; no number_of_replicas != "0"
  8. No forbidden ECS fields mapped (event.kind/category/type/outcome)
  9. index_patterns cover every literal index_name emitted by the vendor's .vrl parsers

Usage:
    python3 scripts/verify_index_templates.py            # all vendors
    python3 scripts/verify_index_templates.py xage       # one or more vendors
    python3 scripts/verify_index_templates.py --self-test

ponytail: index_name extraction is a regex over string literals only. Dynamic routes built by
string concatenation are reported as UNKNOWN rather than failed. Upgrade to a VRL-aware check
only if concatenated index_name routing becomes common.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "vrl-parsers"

FORBIDDEN_ECS = ("event.kind", "event.category", "event.type", "event.outcome")
DYNAMIC_ROUTE_MANIFEST = {
    "checkpoint": {
        "checkpoint-auth", "checkpoint-other", "checkpoint-policy", "checkpoint-system",
        "checkpoint-threat", "checkpoint-traffic",
    },
    "fortigate": {
        "fortigate-event", "fortigate-general", "fortigate-other", "fortigate-traffic", "fortigate-utm",
    },
}
CENTRAL_FAILURE_INDEX = "failed-parse"
# Any assignment (not comparison): capture the first non-space RHS character.
# A '"' means a plain string literal; anything else is dynamic (variable/concat).
INDEX_NAME_ASSIGN_RE = re.compile(r"\.index_name\s*=(?!=)\s*(\S)")
# Literal assignment: .index_name = "value"
INDEX_NAME_RE = re.compile(r'\.index_name\s*=\s*"([^"]+)"')

# concern #186: mandatory mapping-explosion guard. Vendors below are documented
# deviations; everything else must be exactly TOTAL_FIELDS_LIMIT.
TOTAL_FIELDS_LIMIT = 2000
TOTAL_FIELDS_EXCEPTIONS = {"gcp-audit": 3000}
# "limit" may sit under any nesting/dotting of total_fields; ES accepts both, and
# accepts the value as int or string. Match the serialized settings blob.
TOTAL_FIELDS_RE = re.compile(r'total_fields(?:\.limit"|"[^}]*?"limit")\s*:\s*"?(\d+)')


def total_fields_limit(settings_json: str) -> int | None:
    """Extract total_fields.limit from a serialized settings blob, any layout."""
    m = TOTAL_FIELDS_RE.search(settings_json)
    return int(m.group(1)) if m else None


def split_header(text: str) -> tuple[str, str]:
    """Return (header_line, json_body). DevTools files start with a PUT line."""
    head, _, rest = text.partition("\n")
    return head.strip(), rest


def load_template(path: Path) -> tuple[str, dict | None, str | None]:
    text = path.read_text(encoding="utf-8")
    header, body = split_header(text)
    try:
        return header, json.loads(body), None
    except json.JSONDecodeError as exc:
        return header, None, f"invalid JSON after header line: {exc}"


def pattern_matches(pattern: str, name: str) -> bool:
    """Elasticsearch index_patterns globbing: only '*' is special."""
    regex = "^" + ".*".join(re.escape(p) for p in pattern.split("*")) + "$"
    return re.match(regex, name) is not None


def emitted_index_names(vendor_dir: Path) -> tuple[set[str], bool]:
    """Literal index_name values + whether any dynamic assignment exists."""
    names: set[str] = set()
    dynamic = False
    for vrl in vendor_dir.glob("*.vrl"):
        src = vrl.read_text(encoding="utf-8", errors="replace")
        names.update(INDEX_NAME_RE.findall(src))
        if any(first != '"' for first in INDEX_NAME_ASSIGN_RE.findall(src)):
            dynamic = True
    return names, dynamic


def walk_property_paths(properties: dict, prefix: str = "") -> list[str]:
    """Yield dotted field paths, handling both dotted keys and nested properties."""
    out: list[str] = []
    for key, val in properties.items():
        path = f"{prefix}{key}"
        out.append(path)
        if isinstance(val, dict) and isinstance(val.get("properties"), dict):
            out.extend(walk_property_paths(val["properties"], f"{path}."))
    return out


def check_vendor(vendor_dir: Path) -> tuple[list[str], list[str]]:
    """Return (errors, warnings). Only errors fail the run."""
    vendor = vendor_dir.name
    errors: list[str] = []
    warnings: list[str] = []

    legacy_path = vendor_dir / f"index-template-{vendor}.json"
    comp_path = vendor_dir / f"index-template-{vendor}-composable.json"

    if not legacy_path.exists():
        errors.append(f"missing {legacy_path.relative_to(ROOT)}")
    if not comp_path.exists():
        errors.append(f"missing {comp_path.relative_to(ROOT)} (concern #45: TWO files required)")
    if errors:
        return errors, warnings

    legacy_hdr, legacy, legacy_err = load_template(legacy_path)
    comp_hdr, comp, comp_err = load_template(comp_path)
    if legacy_err:
        errors.append(f"{legacy_path.name}: {legacy_err}")
    if comp_err:
        errors.append(f"{comp_path.name}: {comp_err}")
    if legacy is None or comp is None:
        return errors, warnings

    # 2. DevTools headers
    if legacy_hdr != f"PUT _template/{vendor}":
        errors.append(f"{legacy_path.name}: header is {legacy_hdr!r}, expected 'PUT _template/{vendor}'")
    if comp_hdr != f"PUT _index_template/{vendor}":
        errors.append(f"{comp_path.name}: header is {comp_hdr!r}, expected 'PUT _index_template/{vendor}'")

    # 4. Envelope matches endpoint
    if "template" in legacy:
        errors.append(f"{legacy_path.name}: legacy shape must use top-level settings/mappings, not 'template'")
    if "template" not in comp:
        errors.append(f"{comp_path.name}: composable shape requires 'template' wrapper")
    if "priority" not in comp:
        errors.append(f"{comp_path.name}: composable shape requires 'priority'")

    legacy_map = legacy.get("mappings")
    comp_map = comp.get("template", {}).get("mappings")
    legacy_settings = legacy.get("settings", {})
    comp_settings = comp.get("template", {}).get("settings", {})

    if legacy_map is None:
        errors.append(f"{legacy_path.name}: no 'mappings'")
    if comp_map is None:
        errors.append(f"{comp_path.name}: no 'template.mappings'")
    if legacy_map is None or comp_map is None:
        return errors, warnings

    # 5. Identical mapping bodies
    if legacy_map != comp_map:
        errors.append("mapping bodies differ between legacy and composable (concern #45: must be identical)")

    # 5b. Identical index_patterns
    if legacy.get("index_patterns") != comp.get("index_patterns"):
        errors.append("index_patterns differ between legacy and composable")

    # 6. date_detection
    if legacy_map.get("date_detection") is not False:
        errors.append("mappings.date_detection must be false (index-template-guide.md rule 1)")

    # concern #184: dynamic_templates never fire under dynamic:false -> dead config that
    # misleads reviewers into thinking new strings stay searchable. Pick one profile.
    if legacy_map.get("dynamic") is False and legacy_map.get("dynamic_templates"):
        errors.append(
            'mappings has both "dynamic": false and dynamic_templates (concern #184: '
            "dynamic templates only fire while mapping an unmapped field; pick one profile)"
        )

    # 7. Forbidden / restricted settings
    for label, settings in (("legacy", legacy_settings), ("composable", comp_settings)):
        flat = json.dumps(settings)
        if "default_pipeline" in flat:
            errors.append(f"{label} settings: index.default_pipeline is FORBIDDEN (rejects all docs if absent)")
        idx = settings.get("index", settings)
        replicas = idx.get("number_of_replicas")
        if replicas is not None and str(replicas) != "0":
            errors.append(f"{label} settings: number_of_replicas must be \"0\", got {replicas!r}")

        # concern #186: total_fields.limit must be 2000 (ES default 1000 drops docs).
        # Matches dotted and nested settings layouts alike.
        expected = TOTAL_FIELDS_EXCEPTIONS.get(vendor, TOTAL_FIELDS_LIMIT)
        found = total_fields_limit(flat)
        if found is None:
            errors.append(f"{label} settings: missing index.mapping.total_fields.limit (concern #186: must be {expected})")
        elif found != expected:
            errors.append(f"{label} settings: total_fields.limit is {found}, expected {expected} (concern #186)")

    # 8. Forbidden ECS fields
    props = legacy_map.get("properties", {})
    for path in walk_property_paths(props):
        if path in FORBIDDEN_ECS:
            errors.append(f"forbidden ECS field mapped: {path} (concern #87)")

    # 9. Route coverage
    patterns = legacy.get("index_patterns") or []
    if not patterns:
        errors.append("no index_patterns")
    else:
        names, dynamic = emitted_index_names(vendor_dir)
        names.discard(CENTRAL_FAILURE_INDEX)  # Covered by vrl-parsers/index-template-failed-parse*.json.
        names.update(DYNAMIC_ROUTE_MANIFEST.get(vendor, set()))
        for name in sorted(names):
            if not any(pattern_matches(p, name) for p in patterns):
                errors.append(f"index_name {name!r} not covered by index_patterns {patterns} (concern #166)")
        if dynamic and vendor not in DYNAMIC_ROUTE_MANIFEST:
            warnings.append(
                "parser assigns .index_name from a non-literal expression; "
                "route coverage for that path must be verified manually"
            )

    return errors, warnings


def self_test() -> None:
    assert pattern_matches("xage", "xage")
    assert pattern_matches("xage-*", "xage-other")
    assert not pattern_matches("xage-*", "xage")
    assert not pattern_matches("xage", "xage-other")
    assert pattern_matches("*", "anything")
    assert split_header('PUT _template/x\n{"a":1}') == ("PUT _template/x", '{"a":1}')
    assert walk_property_paths({"a": {"type": "date"}, "b": {"properties": {"c": {}}}}) == ["a", "b", "b.c"]
    assert INDEX_NAME_RE.findall('.index_name = "xage-other"') == ["xage-other"]
    assert INDEX_NAME_ASSIGN_RE.findall('.index_name = "xage"') == ['"']
    assert INDEX_NAME_ASSIGN_RE.findall(".index_name = _route") == ["_"]
    assert INDEX_NAME_ASSIGN_RE.findall('.index_name = "a"\n.index_name = _r') == ['"', "_"]
    assert INDEX_NAME_ASSIGN_RE.findall('.index_name == "xage"') == []
    # concern #186 — both settings layouts, int and string values
    assert total_fields_limit('{"index.mapping.total_fields.limit": 2000}') == 2000
    assert total_fields_limit('{"index": {"mapping.total_fields.limit": 2000}}') == 2000
    assert total_fields_limit('{"mapping": {"total_fields": {"limit": 2000}}}') == 2000
    assert total_fields_limit('{"mapping": {"total_fields": {"limit": "2000"}}}') == 2000
    assert total_fields_limit('{"number_of_shards": 1}') is None
    print("self-test OK")


def main() -> int:
    argp = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    argp.add_argument("vendors", nargs="*", help="vendor folder names (default: all)")
    argp.add_argument("--self-test", action="store_true", help="run internal checks and exit")
    args = argp.parse_args()

    if args.self_test:
        self_test()
        return 0

    if args.vendors:
        dirs = [BASE / v for v in args.vendors]
        missing = [d.name for d in dirs if not d.is_dir()]
        if missing:
            print(f"unknown vendor(s): {', '.join(missing)}", file=sys.stderr)
            return 2
    else:
        dirs = sorted(d for d in BASE.iterdir() if d.is_dir() and any(d.glob("*.vrl")))

    failed = 0
    for vendor_dir in dirs:
        errors, warnings = check_vendor(vendor_dir)
        if errors:
            failed += 1
            print(f"FAIL {vendor_dir.name}")
        else:
            print(f"PASS {vendor_dir.name}")
        for err in errors:
            print(f"       - {err}")
        for warn in warnings:
            print(f"       ! {warn}")

    print(f"\n{len(dirs) - failed}/{len(dirs)} vendors PASS")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
