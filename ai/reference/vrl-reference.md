---
description: VRL Reference - Cheat Sheet, Errors (single source pointers)
---

# VRL Reference

> 📋 **STUB** — this file is a quick cheat sheet only. For full patterns, templates, and concerns, follow the links below.

## Single Source of Truth — Where to look

| Topic | Authoritative source |
|-------|----------------------|
| Active concerns + workflow steps | `../workflows/log-to-vrl.md` |
| VRL syntax gotchas + error codes | `.ai/reference/vrl-syntax-rules.md` |
| Parser templates (CEF/JSON/KV/CSV/Syslog 3-tier + Generic) | `.ai/reference/vrl-templates.md` |
| 🌳 Quick decision trees (format, subtype, severity, etc.) | `.ai/reference/vrl-decision-trees.md` |
| Performance & optimization patterns | `.ai/reference/vrl-performance.md` |
| ECS mapping philosophy + auto-capture | `.ai/reference/ecs-mapping-philosophy.md` |
| Smart auto-capture Pattern 1+2 | `.ai/reference/vrl-auto-capture.md` |
| ECS standardized field reference | `.ai/reference/ECS-STANDARD.md` |
| Index template generation rules | `.ai/reference/index-template-guide.md` |
| Vendor-specific field mappings | `vrl-parsers/{vendor}/FIELD-MAPPING.md` |

> ⚠️ **DO NOT add new patterns/templates here**. Add them to the authoritative source above. This file is for quick reference only.

---

## Quick Cheat Sheet

| Task | Code | Concern |
|------|------|---------|
| Check field exists | `if exists(.field) { }` | — |
| Cast raw input string | `string!(.message)` (raw `.message` only) | #129 |
| Cast post-merge field | `string(.field) ?? ""` | #129 |
| Cast int (raw) | `to_int!(.field)` | — |
| Cast int (post-merge) | `_v, _e = to_int(.field); if _e == null { ... }` | #129 |
| Handle fallible | `val, err = func(); if err == null { }` | — |
| Merge to root (JSON) | `. = merge(., object(parsed) ?? {}, deep: true)` | #124 |
| Merge to root (CEF/KV) | `. = merge(., object(parsed), deep: true)` (object-typed → no `?? {}`) | #21, #48 |
| Delete field | `del(.field)` | #61 allowed cleanup only |
| Copy field | `.target = .source` | #63 raw-preserving default |
| Split string | `parts = split(str, ":", limit: 2)` | — |
| Last array element | `_v, _e = get(_arr, [length(_arr) - 1])` | #122 |
| Contains check | `if contains(str, "CEF:") { }` | — |
| Validate IPv4 | `if is_ipv4(val) { }` | #110 |
| Nullish guard | `if !is_nullish(val) { }` (catches null/""/" "/"-") | #36, #76 |
| Rename parser-owned derived keys only | `. = map_keys(.) -> \|key\| { downcase(key) }` — never blanket-normalize vendor raw passthrough | #37, #177 |
| Filter keys | `. = object!(filter(.) -> \|k, _v\| { k != "x" })` | #37 |
| Compact + null | `. = compact(., recursive: true, string: true)` | #112 |
| JSON detection | `if is_json(val, variant: "object") { }` | #39 |
| Per-task test artifacts | `input/{identifier}/test-input.json` + `input/{identifier}/parsing.vrl` + `input/{identifier}/output.json`; identifier canonical lowercase filesystem-safe | workflow Step 0.5 | Capture current full raw lines immediately and verify all events. After compaction, recover exact lines from accessible original task history or artifacts before asking; never reconstruct from a summary. Otherwise reuse the fixture or extract exact or compatible samples from `vrl-parsers/{vendor}/SAMPLES.md`, following workflow Step 0.5. After final PASS, retain `output.json` as a pretty-printed JSON array: `jq -s '.' output.json > output.tmp && mv output.tmp output.json`. Do not mislabel JSONL as `.json`; retain raw samples in `SAMPLES.md`; delete test-input.json and temporary parsing.vrl. |
| Per-task test | `./test-vrl.sh input/{identifier}/parsing.vrl input/{identifier}/test-input.json input/{identifier}/output.json` | workflow Step 7 |

---

## Common VRL Errors (Quick Lookup)

| Code | Error | Quick Fix | Detail |
|------|-------|-----------|--------|
| E101 | Regex unsupported (lookahead/lookbehind) | Use `replace()` + `split()` | concern #56 |
| E103 | Unhandled fallible | Use `!` (raw only) or `, err =` | — |
| E106 | `parse_timestamp()` extra arg | TZ encoded in format string (`%z`, `%:z`) | concern #49 |
| E110 | Type undefined | Save to local var first | concern #53 |
| E203 | `else` placement | `} else {` SAME LINE as `}` | concern #31 |
| E203 (closure) | Closure if/else multi-line | Single line in `map_values`/`map_keys`/`for_each` | concern #123 |
| E203 (array) | Dynamic array index | Use `get(arr, [idx])` | concern #30, #122 |
| E400 | `exists()` + function call | `exists()` only takes field path | — |
| E620 | Abort on infallible | Drop `!` post-merge OR use `string(.x) ?? ""` | concern #48, #109, #129 |
| E630 | Fallible in function arg | Use `string(.x) ?? ""` pattern | concern #50, #129 |
| E651 | `??` on infallible | Just-assigned field; save to local var | concern #148 |
| E900 | Unused variable | Remove or prefix `_` | concern #22 |

---

## Production Bug Patterns — Lessons Learned

> 📌 Full case studies → `.ai/reference/vrl-syntax-rules.md`

| Pattern | Symptom | Fix | Concern |
|---------|---------|-----|---------|
| `merge!()` post-parse | E620 in Vector 0.36.0 | JSON: `merge(., object(parsed) ?? {})` · CEF/KV: `merge(., object(parsed))` (no `!`, no `?? {}`) | #124, #48 |
| `string!()` on null JSON | Abort → entire batch dropped | `string(.field) ?? ""` | #129 |
| `parse_regex().captures[0]` | E110 — captures key doesn't exist | Use named groups `(?P<name>...)` | — |
| `exists()` returns true for null | IP defaults bypassed | Add `&& .field != null` | — |
| JSON date field gets boolean | `mapper_parsing_exception` → batch drop | JSON only: sanitize after `map_values` bool→string. KV boolean = malformed phantom; fail-route. | concern #100, #137, #142 |
| Field type conflict (text vs long vs object) | Kibana ⚠️ conflict warning | Force string + index template `keyword` | concern #137 |
| Manual regex over native parser | Fragile, breaks on key reorder | Use `parse_cef`/`parse_json`/`parse_kv` first, regex fallback only | concern #85 |
| Truncated/partial IP to ES `ip` field | Batch reject (374-2694 events lost) | IP validation block at Section 5 | concern #110 |
| `"N/A"` in vendor IP field | `mapper_parsing_exception` | Strip + validate before sink | concern #130 |
| Root overwrite `. = parse_json!(.message)` | Envelope fields lost | Always merge JSON: `. = merge(., object(parsed) ?? {})` | concern #124, #145 |

---

## Section Numbering Convention (per parser)

```
Section 1: SAVE ORIGINAL MESSAGE + .parser_version
Section 2: PARSE (with 2a-2f sub-sections)
Section 3: ECS MAPPINGS
Section 4:  INDEX NAME           (bounded routing, inside if _parse_ok)
Section 4a: PRESERVE raw keys    (no blanket vendor-key normalization)
Section 4b: SMART SEVERITY       (shared)
Section 4c: POST-ECS CLEANUP     (shared)
Section 5:  DEFAULTS + IP validation
Section 6:  BOOLEANS (JSON only)
Section 7:  CLEANUP
Section 8:  TIMESTAMP
Section 9:  OFFICE HOURS DETECTION
```

---

## Index Naming (per concern #44/#125/#136/#155)

| Path | Pattern | Example |
|------|---------|---------|
| Default success | `{vendor}` | `airwatch`, `aruba`, `proxmox` |
| Optional finite native type/group | `{vendor}-{bounded-type}` | `fortigate-traffic`, `paloalto-threat` |
| Unknown/unclassified | `{vendor}-other` | `fortigate-other` |
| Hard header/format failure | `failed-parse` + `parser_name` filename stem | `failed-parse`, `fortigate-kv` |

---

## Output Fields

| Field | Requirement | Source | Concern |
|-------|-------------|--------|---------|
| `.event.original` | Mandatory by default; traffic-only deletion requires explicit approval | Exact raw log captured before working-copy sanitization | #2, #66, #125 |
| `.parser_version` | Mandatory | Header version (Section 1) | #150 |
| `.rule.name` | Conditional | Native vendor rule/event identifier only | #4, #105, #128, #146 |
| `.type` / `.subtype` | Conditional | Native vendor classification or documented finite group | #44, #135, #157 |
| `.event.dataset` | Mandatory | Bare `{vendor}` or lowercase vendor/type hierarchy | #77 |
| `.event.created` | Conditional | Valid parsed device event time | #108 |
| `.timestamp` | Mandatory | Valid device/syslog time fallback | #108 |
| `.syslog_timestamp` | Conditional, syslog only | Valid parsed syslog header time | #107 |
| `@timestamp` | Mandatory | `now()` always | — |
| `.ecs.version` | Mandatory | `"8.11.0"` | — |
| `.source.ip`/`.destination.ip` | Mandatory only where parser contract requires endpoint tuple | Validated raw IP or approved last-resort fallback | #88, #110 |
| `.source.port`/`.destination.port` | Mandatory only where parser contract requires endpoint tuple | Validated raw port or approved fallback | #88 |
| `.index_name` | Mandatory | Bounded routing | #44, #125, #155 |
| `.office_hours_status` | Mandatory when office-hours processing applies | `"within"`/`"outside"` | #11, #149 |
| `.parsed_status` | Mandatory for syslog | `"success"`/`"failure"` | #125 |
| `.parse_error` | Conditional on failure | Error reason | #125 |
