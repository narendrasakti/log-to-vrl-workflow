#!/usr/bin/env python3
"""
Pre-flight validation for VRL parser output.

Usage:
    ./validate-vrl-output.py <output.json>
    ./validate-vrl-output.py output.json --vendor fortigate --format cef

Validates the JSON output of `./test-vrl.sh` against parser concerns:
  - Vendor payload field coverage when --check-field-coverage is enabled
  - Mandatory fields presence (concern #2, #4, #44, #107, #108, #149, #150)
  - Field type sanity (concern #110, #126, #137)
  - Office hours value (concern #11, #149)
  - Index name pattern (concern #44, #125, #136)
  - Forbidden fields (concern #87)
  - Common anti-patterns (concern #104 duplicates, #135 subtype=severity)

Exit code:
  0 = all checks passed
  1 = one or more validation failures
  2 = usage error
"""

import argparse
import json
import ipaddress
from datetime import datetime
import re
import sys
from typing import Any, Dict, List, Optional, Set

# ─────────── ANSI colors ───────────
GREEN = "\033[92m"
RED = "\033[91m"
YELLOW = "\033[93m"
BLUE = "\033[94m"
GREY = "\033[90m"
RESET = "\033[0m"
BOLD = "\033[1m"


def ok(msg: str) -> None:
    print(f"  {GREEN}✓{RESET} {msg}")


def fail(msg: str) -> None:
    print(f"  {RED}✗{RESET} {msg}")


def warn(msg: str) -> None:
    print(f"  {YELLOW}⚠{RESET} {msg}")


def info(msg: str) -> None:
    print(f"  {BLUE}ℹ{RESET} {msg}")


# ─────────── Validators ───────────

MANDATORY_FIELDS = [
    ("event.original", "concern #2 — raw log preserved"),
    ("observer.vendor", "mandatory parser vendor identity"),
    ("observer.product", "mandatory parser product identity"),
    ("parser_version", "concern #150 — version visibility"),
    ("@timestamp", "ingest time"),
    ("ecs.version", "ECS version"),
    ("event.dataset", "concern #77 — vendor.type lowercase"),
    ("index_name", "concern #44/#125 — routing"),
    ("office_hours_status", "concern #11/#149"),
]

OPTIONAL_BUT_RECOMMENDED = [
    ("rule.name", "concern #4 — main event identifier"),
    ("event.created", "concern #108 — device event time"),
    ("timestamp", "concern #108 — queryable time"),
    ("source.ip", "concern #88/#110"),
    ("destination.ip", "concern #88/#110"),
]

FORBIDDEN_FIELDS = [
    ("event.outcome", "concern #87 — manual interpretation FORBIDDEN"),
    ("event.kind", "manual classification FORBIDDEN"),
    ("event.category", "manual classification FORBIDDEN"),
    ("event.type", "manual classification FORBIDDEN"),
]

SYSLOG_REQUIRED = [
    ("parsed_status", "concern #125"),
]

# Category-aware expected fields (concern #4, ECS-STANDARD.md)
# Triggered automatically based on detected category OR via --category flag.
CATEGORY_EXPECTED = {
    "http": [
        ("http.request.method", "HTTP method (GET/POST/etc)"),
        ("http.response.status_code", "HTTP status code"),
        ("url.domain", "request domain"),
        ("user_agent.original", "client UA"),
    ],
    "waf": [
        ("event.action", "WAF action (log/block/challenge/skip)"),
        ("rule.name", "matched WAF rule"),
        ("event.severity_class", "severity"),
        ("source.ip", "attacker IP"),
        ("http.request.method", "request method"),
        ("url.domain", "target host"),
    ],
    "firewall": [
        ("event.action", "firewall verdict (allow/deny/drop)"),
        ("source.ip", "src IP"),
        ("destination.ip", "dst IP"),
        ("rule.name", "matched rule"),
    ],
    "auth": [
        ("user.name", "authenticating user"),
        ("event.action", "auth action (login/logout/failure)"),
        ("source.ip", "client IP"),
    ],
    "endpoint": [
        ("host.name", "endpoint hostname"),
        ("process.name", "process name (or executable)"),
        ("event.action", "process action (start/exec/etc)"),
    ],
    "network": [
        ("source.ip", "src IP"),
        ("destination.ip", "dst IP"),
        ("network.transport", "L4 protocol (tcp/udp)"),
    ],
}

# Auto-detect category from output fields/values (best-effort)
def detect_category(event: Dict) -> Optional[str]:
    typ = (event.get("type") or "").lower()
    dataset = ((event.get("event") or {}).get("dataset") or "").lower()
    has_http = bool(get_nested(event, "http.request.method") or get_nested(event, "http.response.status_code"))
    has_waf = "waf" in typ or "waf" in dataset or "firewall" in typ or "firewall" in dataset
    has_process = bool(get_nested(event, "process.name") or get_nested(event, "process.executable"))
    has_user_auth = bool(get_nested(event, "user.name")) and ("auth" in typ or "login" in typ or "audit" in typ or "auth" in dataset)
    source_ip = get_nested(event, "source.ip")
    destination_ip = get_nested(event, "destination.ip")
    has_network = bool(
        source_ip and destination_ip
        and source_ip != "0.0.0.0" and destination_ip != "0.0.0.0"
    )

    if has_http and has_waf:
        return "waf"
    if has_http:
        return "http"
    if has_user_auth:
        return "auth"
    if has_process:
        return "endpoint"
    if "firewall" in typ or "firewall" in dataset:
        return "firewall"
    if has_network:
        return "network"
    return None


def get_nested(obj: Dict, path: str) -> Optional[Any]:
    """Get value from nested dict by dotted path."""
    parts = path.split(".")
    cur = obj
    for p in parts:
        if isinstance(cur, dict) and p in cur:
            cur = cur[p]
        else:
            return None
    return cur


def reject_json_constant(value: str) -> None:
    raise json.JSONDecodeError(f"Non-JSON numeric constant {value}", value, 0)


def parse_json_object(value: Any) -> Optional[Dict]:
    """Parse an object, allowing one bounded JSON-string wrapper."""
    parsed = value
    for _ in range(2):
        if isinstance(parsed, dict):
            return parsed
        if not isinstance(parsed, str):
            return None
        try:
            parsed = json.loads(parsed, parse_constant=reject_json_constant)
        except json.JSONDecodeError:
            return None
    return parsed if isinstance(parsed, dict) else None


def extract_vendor_payload(event: Dict) -> Optional[Dict]:
    """Recover JSON at a known raw, syslog or Wazuh CEF message boundary."""
    original = get_nested(event, "event.original")
    boundary = parse_json_object(original)
    if boundary is not None:
        return boundary
    if not isinstance(original, str):
        return None

    # Wazuh's final msg extension contains text or JSON before CEF escape processing.
    if re.match(r"^<\d{1,3}>[A-Z][a-z]{2}\s+\d{1,2} \d{2}:\d{2}:\d{2} CEF:\d+\|Wazuh Inc\.\|Wazuh\|", original):
        _, separator, body = original.partition(" msg=")
        if not separator or not body.strip():
            return None
        if body.lstrip().startswith(('{', '[', '"')):
            return parse_json_object(body)
        return {'msg': body}

    # RFC 5424: <PRI>VERSION TIMESTAMP HOST APP PROCID MSGID SD JSON_BODY.
    # Only inspect the body after a complete header; never recursively hunt JSON.
    match = re.match(
        r"^(?:<\d{1,3}>)?\d+\s+\S+\s+\S+\s+\S+\s+\S+\s+\S+\s+(?:-|\[[^\]]*\])\s+(\{.*\})$",
        original,
    )
    return parse_json_object(match.group(1)) if match else None


def validate_vendor_field_coverage(
    event: Dict, aliases: Dict[str, str], exclusions: Set[str]
) -> List[str]:
    """Require exact vendor values, types and structure; aliases are explicit."""
    print(f"\n{BOLD}━━━ Vendor field coverage ━━━{RESET}")
    payload = extract_vendor_payload(event)
    if payload is None:
        fail("event.original has no recoverable structured vendor payload")
        return ["vendor payload unavailable"]

    missing = []
    for key, value in payload.items():
        if key in exclusions:
            continue
        output_path = aliases.get(key)
        actual = get_nested(event, output_path) if output_path else event.get(key)
        present = actual is not None if output_path else key in event
        if output_path and value is None:
            parent, _, leaf = output_path.rpartition(".")
            container = get_nested(event, parent) if parent else event
            present = isinstance(container, dict) and leaf in container
        if not present or not same_json(value, actual):
            missing.append(key)

    if missing:
        fields = ", ".join(sorted(missing))
        fail(f"Unsearchable vendor fields: {fields}")
        return [f"unsearchable vendor fields: {fields}"]
    ok(f"All {len(payload)} vendor fields preserve value, type and structure")
    return []


def same_json(left: Any, right: Any) -> bool:
    """JSON equality without Python's bool/int equivalence."""
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(same_json(v, right[k]) for k, v in left.items())
    if isinstance(left, list):
        return len(left) == len(right) and all(same_json(a, b) for a, b in zip(left, right))
    return left == right


def validate_mandatory_fields(event: Dict, vendor: Optional[str] = None) -> List[str]:
    failures = []
    print(f"\n{BOLD}━━━ Mandatory fields ━━━{RESET}")
    for path, reason in MANDATORY_FIELDS:
        val = get_nested(event, path)
        if not isinstance(val, str) or not val.strip():
            fail(f"{path} missing, empty, or not a string ({reason})")
            failures.append(f"missing {path}")
        else:
            ok(f"{path} = {repr(val)[:80]}")
    return failures


def validate_office_hours(event: Dict) -> List[str]:
    failures = []
    print(f"\n{BOLD}━━━ Office hours value (concern #11/#149) ━━━{RESET}")
    oh = event.get("office_hours_status")
    if oh is None:
        fail("office_hours_status missing")
        failures.append("office_hours_status missing")
    elif oh in ("within", "outside"):
        ok(f"office_hours_status = '{oh}'")
    elif oh in ("true", "false", True, False):
        fail(f"office_hours_status = '{oh}' — must be 'within'/'outside' (concern #149)")
        failures.append("office_hours_status wrong values")
    else:
        fail(f"office_hours_status = '{oh}' (unexpected)")
        failures.append("office_hours_status invalid")
    return failures


def validate_index_name(
    event: Dict, vendor: Optional[str], fmt: Optional[str], allowed_routes: Optional[Set[str]] = None
) -> List[str]:
    failures = []
    print(f"\n{BOLD}━━━ Index name pattern (concern #44/#125/#136) ━━━{RESET}")
    idx = event.get("index_name")
    if idx is None:
        fail("index_name missing")
        return ["index_name missing"]

    parsed_status = event.get("parsed_status")
    error = event.get("parse_error") or event.get("parsed_error")
    failed_route = idx == "failed-parse"
    if parsed_status not in (None, "success", "failure"):
        failures.append("parsed_status invalid")
    if error and parsed_status == "success":
        failures.append("error metadata contradicts success status")
    if failed_route and parsed_status == "success":
        failures.append("failed route contradicts success status")
    if failed_route and not isinstance(event.get("parser_name"), str):
        failures.append("failed route requires parser_name")
    if parsed_status == "failure" and not error:
        failures.append("failure requires parse_error reason")
    if fmt != "syslog" and (error or parsed_status == "failure") and not failed_route:
        failures.append("parse failure requires failed-parse route")

    if vendor:
        default_routes = {vendor, f"{vendor}-other", "failed-parse"}
        permitted_routes = default_routes | (allowed_routes or set())
        if idx not in permitted_routes:
            failures.append("index_name outside explicit bounded route contract")
    if failed_route and parsed_status != "failure":
        failures.append("failed-parse route requires failure status")
    if parsed_status == "failure" and vendor and idx not in ("failed-parse", f"{vendor}-other"):
        failures.append("failure status on success route")
    if not failures:
        ok(f"index_name = '{idx}' (bounded route contract)")

    return failures


def report_json_in_string(event: Dict) -> List[str]:
    """Concern #185: flag string fields whose content is a JSON array/object.

    Serialized nested JSON is effectively unsearchable (`text` blob, no term filter,
    no aggregation). Detection is mechanical; the fix is not — per concern #171 an
    unknown/high-variance nested payload may legitimately stay a blob. So this
    REPORTS candidates instead of failing, and the workflow Step 10 checklist
    requires each hit to be either extracted or justified in FIELD-MAPPING.md.
    """
    hits = []
    print(f"\n{BOLD}━━━ Unparsed nested JSON in string fields (concern #185) ━━━{RESET}")

    def walk(node: Any, path: str) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                walk(value, f"{path}.{key}" if path else key)
        elif isinstance(node, list):
            for item in node:
                walk(item, path)
        elif isinstance(node, str):
            text = node.strip()
            if not (text.startswith("{") or text.startswith("[")):
                return
            try:
                decoded = json.loads(text)
            except (ValueError, TypeError):
                return
            if isinstance(decoded, (dict, list)):
                hits.append(path)

    for key, value in event.items():
        # event.original is the raw-fidelity copy by contract, not a parsing miss.
        if key in ("event", "ecs") and isinstance(value, dict):
            for sub, subval in value.items():
                if key == "event" and sub == "original":
                    continue
                walk(subval, f"{key}.{sub}")
        else:
            walk(value, key)

    if hits:
        for path in sorted(set(hits)):
            warn(f"{path} holds serialized JSON — extract scalars to flat keyword "
                 f"fields (#175) or justify the blob in FIELD-MAPPING.md (#171)")
    else:
        ok("No serialized JSON left in string fields")
    return []


def validate_no_forbidden_fields(event: Dict) -> List[str]:
    failures = []
    print(f"\n{BOLD}━━━ Forbidden fields (concern #87) ━━━{RESET}")
    for path, reason in FORBIDDEN_FIELDS:
        val = get_nested(event, path)
        parent, _, leaf = path.rpartition(".")
        container = get_nested(event, parent)
        if isinstance(container, dict) and leaf in container:
            fail(f"{path} present = {repr(val)} ({reason})")
            failures.append(f"forbidden {path}")
    if not failures:
        ok("No forbidden fields detected")
    return failures


def validate_no_duplicate_field_values(event: Dict) -> List[str]:
    failures = []
    print(f"\n{BOLD}━━━ Duplicate field detection (concern #104) ━━━{RESET}")

    # Common duplicate pairs
    pairs_to_check = [
        ("rule.name", "event.action"),
        ("rule.name", "type"),
        ("subtype", "rule.name"),
        ("observer.hostname", "host.name"),
        ("type", "subtype"),
    ]

    flagged = False
    for a, b in pairs_to_check:
        va = get_nested(event, a)
        vb = get_nested(event, b)
        if va is not None and vb is not None and va == vb and isinstance(va, str) and len(va) > 2:
            warn(f"{a} == {b} == {repr(va)} — may be duplicate (concern #104)")
            flagged = True

    if not flagged:
        ok("No duplicate field values detected")
    return failures


def validate_subtype_not_severity(event: Dict) -> List[str]:
    failures = []
    print(f"\n{BOLD}━━━ Subtype ≠ severity (concern #135) ━━━{RESET}")
    subtype = event.get("subtype")
    if subtype is None:
        info("subtype not set (OK — optional per #121)")
        return []

    severity_words = ["critical", "high", "medium", "low", "info", "warning", "error", "debug"]
    if isinstance(subtype, str) and subtype.lower() in severity_words:
        fail(f"subtype = '{subtype}' looks like severity (concern #135)")
        failures.append("subtype looks like severity")
    else:
        ok(f"subtype = '{subtype}' (semantic OK)")
    return failures


def validate_ip_fields(event: Dict) -> List[str]:
    failures = []
    print(f"\n{BOLD}━━━ IP field sanity (concern #110) ━━━{RESET}")

    ip_paths = ["source.ip", "destination.ip", "host.ip", "observer.ip", "related.ip", "client.ip", "server.ip", "source.nat.ip", "destination.nat.ip"]

    for path in ip_paths:
        val = get_nested(event, path)
        if val is None:
            warn(f"{path} not set")
            continue
        members = val if isinstance(val, list) else [val]
        for index, address in enumerate(members):
            try:
                if not isinstance(address, str):
                    raise ValueError("IP must be a string")
                ipaddress.ip_address(address)
            except ValueError:
                fail(f"{path}[{index}] invalid IP: {address!r}")
                failures.append(f"{path}[{index}] invalid IP")

    return failures


def validate_timestamp_sanity(event: Dict) -> List[str]:
    failures = []
    print(f"\n{BOLD}━━━ Timestamp sanity ━━━{RESET}")
    for path in ["@timestamp", "timestamp", "event.created", "syslog_timestamp"]:
        val = get_nested(event, path)
        if val is None:
            continue
        try:
            if path == "timestamp" and isinstance(val, (int, float)) and not isinstance(val, bool):
                if val <= 0:
                    raise ValueError("epoch timestamp must be positive")
                continue
            if not isinstance(val, str) or not re.match(r"^\d{4}-\d{2}-\d{2}T", val):
                raise ValueError("timestamp must be an ISO string or positive epoch")
            parsed = datetime.fromisoformat(val.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                raise ValueError("timezone required")
        except ValueError as exc:
            fail(f"{path}: {exc}")
            failures.append(f"{path} invalid timestamp")
    return failures


def validate_category_expected(event: Dict, category: Optional[str]) -> List[str]:
    """Check category-specific expected ECS fields. Auto-detect if category not provided."""
    failures = []
    if category is None:
        category = detect_category(event)

    if category is None or category not in CATEGORY_EXPECTED:
        print(f"\n{BOLD}━━━ Category-aware ECS check ━━━{RESET}")
        info("Category not detected/specified — skipping category-aware checks")
        return []

    print(f"\n{BOLD}━━━ Category-aware ECS check (category={category}) ━━━{RESET}")
    expected = CATEGORY_EXPECTED[category]
    for path, reason in expected:
        val = get_nested(event, path)
        if val is None or val == "" or val == "0.0.0.0" or val == 0:
            warn(f"{path} missing/default ({reason}) — expected for {category} category")
        else:
            ok(f"{path} = {repr(val)[:60]}")
    return failures  # warnings only, not failures — these are recommendations


def validate_syslog_specific(event: Dict, fmt: Optional[str]) -> List[str]:
    failures = []
    if fmt != "syslog":
        return []

    print(f"\n{BOLD}━━━ Syslog-specific fields (concern #107/#125) ━━━{RESET}")
    for path, reason in SYSLOG_REQUIRED:
        val = get_nested(event, path)
        if val is None:
            fail(f"{path} missing ({reason})")
            failures.append(f"missing {path}")
        else:
            ok(f"{path} = {repr(val)[:60]}")

    parsed_status = event.get("parsed_status")
    if parsed_status not in ("success", "failure"):
        fail(f"parsed_status = '{parsed_status}' — must be 'success'/'failure'")
        failures.append("parsed_status invalid")

    return failures


def validate_event(
    event: Dict,
    vendor: Optional[str],
    fmt: Optional[str],
    category: Optional[str] = None,
    check_field_coverage: bool = False,
    aliases: Optional[Dict[str, str]] = None,
    exclusions: Optional[Set[str]] = None,
    allowed_routes: Optional[Set[str]] = None,
) -> List[str]:
    """Run all validators against a single event. Returns list of failure messages."""
    if not isinstance(event, dict):
        return ["event must be a JSON object"]
    for root in ("event", "ecs"):
        if not isinstance(event.get(root), dict):
            return [f"{root} must be a JSON object"]
    for path in ("type", "event.dataset", "index_name", "parsed_status"):
        value = get_nested(event, path)
        if value is not None and not isinstance(value, str):
            return [f"{path} must be a string"]
    all_failures = []
    if check_field_coverage:
        all_failures.extend(validate_vendor_field_coverage(event, aliases or {}, exclusions or set()))
    all_failures.extend(validate_mandatory_fields(event, vendor))
    all_failures.extend(validate_office_hours(event))
    all_failures.extend(validate_index_name(event, vendor, fmt, allowed_routes))
    all_failures.extend(validate_no_forbidden_fields(event))
    all_failures.extend(report_json_in_string(event))
    all_failures.extend(validate_no_duplicate_field_values(event))
    all_failures.extend(validate_subtype_not_severity(event))
    all_failures.extend(validate_ip_fields(event))
    all_failures.extend(validate_timestamp_sanity(event))
    all_failures.extend(validate_syslog_specific(event, fmt))
    all_failures.extend(validate_category_expected(event, category))
    return all_failures


# ─────────── CLI ───────────


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Pre-flight VRL parser output validation",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Examples:\n"
        "  ./validate-vrl-output.py output.json\n"
        "  ./validate-vrl-output.py output.json --vendor fortigate --format cef\n"
        "  cat output.json | ./validate-vrl-output.py - --vendor proxmox --format syslog\n"
        "  ./validate-vrl-output.py output.json --check-field-coverage "
        "--field-alias event=event_name --field-alias hostname=endpoint_hostname\n",
    )
    parser.add_argument("file", help="JSON output file from test-vrl.sh (use '-' for stdin)")
    parser.add_argument("--vendor", help="Vendor name (for index_name validation)")
    parser.add_argument("--format", choices=["cef", "json", "kv", "csv", "syslog"], help="Parser format")
    parser.add_argument("--category", choices=list(CATEGORY_EXPECTED.keys()), help="Log category for ECS field checklist (auto-detected if omitted)")
    parser.add_argument("--first-only", action="store_true", help="Validate only first event (default: all)")
    parser.add_argument("--check-field-coverage", action="store_true", help="Require every vendor field with exact value, JSON type and structure, including null and empty values")
    parser.add_argument("--field-alias", action="append", default=[], metavar="SOURCE=OUTPUT_PATH", help="Accept a documented collision-safe output path")
    parser.add_argument("--field-exclude", action="append", default=[], metavar="SOURCE", help="Exclude an intentionally non-searchable source field")
    parser.add_argument("--allowed-route", action="append", default=[], metavar="INDEX_NAME", help="Explicit additional bounded index_name route; repeat per permitted typed/grouped route")
    args = parser.parse_args()

    aliases: Dict[str, str] = {}
    for item in args.field_alias:
        if "=" not in item:
            parser.error(f"invalid --field-alias {item!r}; expected SOURCE=OUTPUT_PATH")
        source, output_path = item.split("=", 1)
        if not source or not output_path:
            parser.error(f"invalid --field-alias {item!r}; expected SOURCE=OUTPUT_PATH")
        aliases[source] = output_path
    exclusions = set(args.field_exclude)

    # Load events
    try:
        if args.file == "-":
            content = sys.stdin.read()
        else:
            with open(args.file, "r") as f:
                content = f.read()
    except FileNotFoundError:
        print(f"{RED}File not found: {args.file}{RESET}")
        return 2

    # Preserve physical line numbers, including leading blank lines.
    events: List[Dict] = []
    if not content.strip():
        print(f"{RED}Empty input{RESET}")
        return 2

    # Whole JSON supports pretty objects/arrays; otherwise every JSONL line must parse.
    try:
        data = json.loads(content, parse_constant=reject_json_constant)
        events = data if isinstance(data, list) else [data]
    except json.JSONDecodeError:
        for number, line in enumerate(content.splitlines(), 1):
            if not line.strip():
                continue
            try:
                obj = json.loads(line, parse_constant=reject_json_constant)
            except json.JSONDecodeError as exc:
                fail(f"Line {number}: malformed JSON: {exc}")
                return 1
            if not isinstance(obj, dict):
                fail(f"Line {number}: event must be a JSON object")
                return 1
            events.append(obj)
    if any(not isinstance(event, dict) for event in events):
        fail("Every event must be a JSON object")
        return 1

    if not events:
        print(f"{RED}No valid events found{RESET}")
        return 2

    print(f"{BOLD}Validating {len(events)} event(s){RESET}")
    if args.vendor:
        print(f"  Vendor: {args.vendor}")
    if args.format:
        print(f"  Format: {args.format}")

    total_failures = 0
    events_to_check = events[:1] if args.first_only else events

    for i, event in enumerate(events_to_check):
        if len(events_to_check) > 1:
            print(f"\n{BOLD}{BLUE}═══ Event {i + 1}/{len(events_to_check)} ═══{RESET}")
        failures = validate_event(
            event,
            args.vendor,
            args.format,
            args.category,
            args.check_field_coverage,
            aliases,
            exclusions,
            set(args.allowed_route),
        )
        if failures:
            total_failures += len(failures)
            print(f"\n  {RED}{len(failures)} failure(s) in this event{RESET}")

    print(f"\n{BOLD}━━━ Summary ━━━{RESET}")
    if total_failures == 0:
        print(f"{GREEN}✅ All validations passed ({len(events_to_check)} event(s) checked){RESET}")
        return 0
    else:
        print(f"{RED}❌ {total_failures} total failure(s) across {len(events_to_check)} event(s){RESET}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
