#!/usr/bin/env python3
"""
audit-del-without-map.py — detect flat scalar fields that are del()'d in a VRL
parser but NEVER read/mapped anywhere → silent data loss (concern #176).

This is the non-JSON sibling of concern #171 (nested-object loss). It targets
the denylist-drift bug in CEF/KV/CSV/Syslog parsers: a long block of `del(.x)`
calls that is maintained by hand, where a meaningful vendor field is deleted
before (or without) ever being copied to an ECS field.

Heuristic
---------
For each `del(.token)` where `token` is a FLAT single-segment key (`.src`,
`."URL Category"` — NOT nested `.source.ip`):
  - count every other reference to `.token` in the file (mapping RHS,
    `exists(.token)`, `.y = del(.token)` value-capture, etc.)
  - if the count is 0 → the field is deleted but never consumed → CANDIDATE.

Candidates are split into:
  - REVIEW : likely-meaningful vendor field → verify against SAMPLES.md.
  - noise  : CEF custom-field labels (csNLabel/cnN), Vector/Filebeat envelope
             (.agent/.input/.@metadata), CEF header device*, JSON-RPC envelope.
             Deleting these is expected; listed only for completeness with -v.

A CANDIDATE is NOT automatically a bug — `del()` can be legitimate when the
field is absent from real logs (defensive) or is a true duplicate of another
mapped key. ALWAYS confirm against the parser's SAMPLES.md before "fixing".

Usage
-----
  python3 scripts/audit-del-without-map.py                # scan all parsers
  python3 scripts/audit-del-without-map.py vrl-parsers/paloalto/paloalto-cef.vrl
  python3 scripts/audit-del-without-map.py -v             # include noise group
"""
import re, sys, glob, os

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "vrl-parsers")

# Exact keys whose deletion carries no vendor payload.
NOISE = {
    "message", "host", "file", "tags", "source_type", "labels",
    "cefVersion", "jsonrpc", "method", "params", "agent", "input",
    "@metadata", "@class", "@timestamp",
}
# Prefixes treated as noise: CEF header device*, CEF custom slots cs/cn/c6a/flexString/flexNumber
# *Label, locals, and "cef" meta. cs/cn VALUE keys (cs1, cn2) are translate_custom_fields
# leftovers — already promoted to their label name, so the raw slot is a safe duplicate.
NOISE_EXACT_RE = re.compile(r'^(cs|cn|c6a|flexString|flexNumber)\d+(Label)?$')
NOISE_PREFIX = ("device", "_", "cef")


def other_refs(text, token):
    esc = re.escape(token)
    stripped = re.sub(r'del\(' + esc + r'\)', '', text)
    value_del = len(re.findall(r'=\s*del\(' + esc + r'\)', text))
    return len(re.findall(esc + r'(?![A-Za-z0-9_])', stripped)) + value_del


def is_flat(tok):
    inner = tok[1:]
    return inner.startswith('"') or '.' not in inner


def classify(key):
    if key in NOISE or key.startswith(NOISE_PREFIX) or NOISE_EXACT_RE.match(key):
        return "noise"
    return "review"


def scan(path):
    text = open(path, encoding="utf-8", errors="replace").read()
    review, noise, seen = [], [], set()
    for t in re.findall(r'del\((\.[^)]+)\)', text):
        t = t.strip()
        if t in seen or not is_flat(t):
            continue
        seen.add(t)
        if other_refs(text, t) == 0:
            (noise if classify(t[1:].strip('"')) == "noise" else review).append(t)
    return review, noise


def has_catchall(text):
    # JSON parsers using the concern #171 hybrid catch-all capture leftover keys
    # via for_each(keys(.)) → flatten, so a literal-ref scan can't see the "read".
    return "flatten(" in text and ("for_each" in text or "map_keys" in text)


def main():
    verbose = "-v" in sys.argv
    nonjson_only = "--nonjson" in sys.argv
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    files = [args[0]] if args else sorted(glob.glob(os.path.join(ROOT, "*", "*.vrl")))
    flagged = 0
    for f in files:
        review, noise = scan(f)
        text = open(f, encoding="utf-8", errors="replace").read()
        catchall = has_catchall(text)
        if nonjson_only and (f.endswith("-json.vrl") or catchall):
            continue
        if not review and not (verbose and noise):
            continue
        rel = os.path.relpath(f, os.path.join(ROOT, ".."))
        tag = "  [JSON catch-all #171 — likely captured, low signal]" if catchall else ""
        if review:
            if not catchall:
                flagged += len(review)
            print(f"\n### {rel}  — REVIEW ({len(review)}){tag}")
            print("  " + ", ".join(review))
        if verbose and noise:
            print(f"    noise ({len(noise)}): " + ", ".join(noise))
    print(f"\n=== {flagged} non-catch-all REVIEW candidate(s). Verify each against the parser's SAMPLES.md before changing. ===")
    return 1 if flagged else 0


if __name__ == "__main__":
    sys.exit(main())
