# Reference Read-Map (per format)

> 🧭 **START HERE for Step 3 (READ REFERENCES).** Token-lean loading: load **General** +
> your **one format section** — not every reference file.
>
> **Detect format first** (Step 4 cues): `CEF:0|` → CEF · `{ ... }` → JSON · `k=v k=v` → KV ·
> `<PRI>` or `TS HOST TAG: body` → Syslog · positional `a,b,c,d` → CSV.
>
> ⚠️ **Don't read whole files.** `grep` the named heading and read that chunk only
> (detail: `.ai/token-optimization.md` Part B). Headings below are stable anchors.
>
> Use General and every matching format section. Read named headings, not unrelated sections.
> For required references, record the decision and evidence in the workflow’s Concern Resolution Ledger.
>
> ℹ️ **This file IS the format→concern applicability map** (the "tags"). Each format section
> lists its format-specific concerns; everything in **General** applies to all formats. Keep
> the mapping here single-source — don't scatter `[JSON]`/`[CEF]` tags across 170 concern rows
> (that drifts). Add a concern number to a section here when a new format-specific rule lands.

---

## General — read for ALL formats

**Files (always):**
- `.ai/reference/kb-consistency-validation.md` — mandatory semantic consistency gate for changed knowledge, workflow, examples, and templates
- `.ai/reference/ECS-STANDARD.md` — ECS field reference (the mapping authority; read fully)
- `.ai/reference/ecs-mapping-philosophy.md` — ECS-vs-flat decision tree
- `.ai/reference/vrl-templates.md` → heading **"Shared Sections (4a-9)"** — shared blocks and First-draft verification; retain headings and justify format-specific N/A blocks
- `.ai/reference/vrl-performance.md` — perf patterns (single-pass, early-abort, accumulator)
- `.ai/reference/index-template-guide.md` — when building the index template (Step 9)
- `.ai/reference/date-ip-mapping-safety.md` — date/ip field safety: no raw string→date/ip, `ignore_malformed`, tz-aware parsing (#178)
- `.ai/reference/vrl-auto-capture.md` — *optional*: smart auto-capture for logs with many vendor fields (#92–#96)

**Cross-cutting concerns (apply to every parser):**
- Fidelity / no-fabrication: #87, #103, #104, #105, #128
- Timestamp & TZ: #58, #67, #108, #172 (multi-type: per-type event-time → `event.created`; envelope ts → `event.ingested`), #178 (no raw string→`date`/`ip` field, `ignore_malformed` di template, tz-aware/`dtz` — `date-ip-mapping-safety.md`)
- Severity routing (official-spec ONLY): #54, #91 → `vrl-syntax-rules.md` heading **"Smart Severity Routing"**
- Office hours: #11, #52, #74, #98
- Raw-key preservation + post-ECS cleanup: #43, #38, #68, #90, #112, #177 (STANDARD: keep vendor raw passthrough names/casing; never blanket `map_keys()`/snake_case them. Normalize parser-owned derived keys only.)
- `del()` without ECS mapping = silent data loss (flat scalar): #176 (audit: `scripts/audit-del-without-map.py --nonjson`)
- IP defaults / validation: #110, #13, #23, #173 (`ip` field needs per-value validation; helper IP arrays → keyword; `related.ip` = validated CIDR pivot), #174 (endpoint/user-centric event: `source.ip` fallback ← `host.ip`; `related.ip` absorbs indicator/highlight IPs)
- `del()` order + raw preservation: #40, #144, #170
- E620/E630 `string(.f) ?? ""` cross-version pattern: #129, #9, #48
- Syntax gotchas WAJIB (pasangan #129): #148 (`string()` infallible setelah assign string → `??` = E651; precedence `+` > `??`), #161 (path sudah ter-narrow → route lewat local var), #158/#109 (`type!()` pada tipe statis = E620), #162 (`del()` dalam guard `is_object`/`is_array` → JANGAN `object!()`/`array!()`), #167 (guard tipe sebelum akses)
- Section structure + parser layout: #111, #6, #71, #72, #74, #98
- Field audit sebelum finalize: #147 (prefixed duplicate `req_*`/`device_*` — pilih satu, jangan dobel)
- Multi-type routing + dataset naming: #155, #169, #172, #156 (per-type timestamp), #163 (syslog header IP-count variant)
- Index template sync: #166, #178 (`date`/`ip` mapping safety + `ignore_malformed`)
- Docs discipline setelah parser berubah: #149, #150 (changelog + FIELD-MAPPING wajib update, bukan opsional)
- Parse-failure routing: #154 (fallback route wajib finite, no `-unknown`)
- Failure metadata field pair: `parsed_status` + `parse_error` (KANONIK). `parsed_error` = legacy, jangan dipakai untuk parser baru dan jangan di-rename di produksi tanpa review mapping/dashboard/rollover. ⚠️ index template baru/diupdate WAJIB map `parse_error` sebagai `keyword`.
- Serialization-layer walk + raw boundary: inspect collector envelope → embedded/pre-parsed transport object → vendor body; inventory/copy every selected-inner transport/header field; inner values override same-named outer collector metadata; `event.original` excludes collector-only metadata; test wrapped + direct + conflicting-metadata forms
- Structural JSON-string boundary may unwrap once; arbitrary JSON-looking vendor leaf strings remain strings. Strip BOM/null bytes at every JSON working layer: #151, #152
- Index template + ES-safety: #44, #45, #100, #140, #184 (mapping profile gate: MEASURE distinct-paths + type-conflicts on any preserved raw subtree before shipping; omit root `mappings.dynamic: false`; document object-level restrictions; map new strings to `keyword`)
- Versioning / docs discipline (same session): #46, #47, #100, #101

**Look up a concern:** `grep -n '^| 87 |' .ai/workflows/log-to-vrl.md` (1-line summary) →
`grep -n 'concern #87' .ai/reference/vrl-syntax-rules.md` (code/pattern detail).

---

## JSON

General **+**:
- Template: `vrl-templates.md` heading **"JSON Template"**
- Concerns: #124 (merge `object(parsed) ?? {}`), #119 (strip control chars), #120 (double-encode unwrap), #116 (boolean→string), #139 (test-input wrap), #137 revised (polymorphic type matrix + active-mapping-directed normalization + item-level bulk failures), #171 revised (nested raw retention: explicit helpers first; generic catch-all only for proven dynamic nested schemas, not flat JSON), #175 (array-of-objects JSON-string → extract scalar to flat keyword array for Kibana filterability), #185 (`validate-vrl-output.py` melaporkan string yang isinya JSON — tiap hit WAJIB diekstrak (#175) atau dijustifikasi di FIELD-MAPPING.md (#171); jangan didiamkan), #62/#67/#138/#145 (json specifics), #153, #167, #180 (line-integrity + concat salvage + polymorphic quarantine untuk JSON file-source)
- Reminder: `parse_json` returns type `any` → `object(parsed) ?? {}` (bare = E630, `object!()` = E620). NEVER `merge!()`.

## CEF

General **+**:
- Template: `vrl-templates.md` heading **"CEF Template"**
- Concerns: #7 (int coercion + range-check), #25/#42/#51 (`cs*`/`cn*` custom fields, `translate_custom_fields`), #26/#28/#29 (label mapping, nested quotes, delimiter leak), #53 (epoch-ms division → E110), #165/#179 (custom-field edge cases), #176 (`del()` w/o mapping = silent loss — audit the denylist block)
- `parse_cef` returns `object` → `merge(., object(parsed), deep: true)` (NO `?? {}`, that's E651).

## KV (key=value)

General **+**:
- Template: `vrl-templates.md` heading **"KV Template (Key-Value)"**
- Concerns: #1 (boolean handling), #117 (replace-regex perf), #142 (phantom booleans from truncation), #143 (KV specifics), #176 (`del()` w/o mapping = silent loss — audit the denylist block), #181 (closed allowlist rescue: `unmapped_kv` + `unmapped_keys`)
- Closed-profile KV standard: allowlist root fields, rescue unknown pairs to `unmapped_kv` + `unmapped_keys`, map both explicitly in the index template. FortiGate KV is the reference pattern.
- `parse_key_value` returns `object` → `merge(., object(parsed), deep: true)` (NO `?? {}`).

## Syslog

General **+**:
- Template: `vrl-templates.md` heading **"Syslog Templates (3-Tier Strategy"** + **"Shared Sections"**
- ⭐ Pre-gen assessment WAJIB: `vrl-syntax-rules.md` heading **"Syslog Pre-Generation Assessment"** (#102) — pick header format + body tier BEFORE generating
- ⭐ Routing/fallback (3-tier): `vrl-syntax-rules.md` heading **"Syslog Routing & Fallback Pattern"** (#125, #164) — header-fail → `failed-parse`; header-OK + body-fail/unclassified → `{vendor}-other` + `event.dataset="{vendor}"`; classified success → flat `{vendor}` by default or an explicitly bounded typed/grouped route
- Header + `syslog_*` fields: headings **"Syslog Header Extraction"** (#107), **"`syslog_*` Fields"** (#121)
- type/subtype: heading **"Type/Subtype Strategy for Syslog Parsers"** (#157)
- parse_syslog vs regex: heading **"parse_syslog() vs Regex Decision"** (#127) — use `parse_syslog()` ONLY if `<PRI>` present; relay format (`TS IP HOST TAG:`) → regex
- Concerns: #102, #107, #125, #127, #146 (no `body_raw`), #157, #164, #32/#34 (fragment/truncation), #58 (RFC 3164 TZ — no offset info, assess WIB/UTC), #176 (`del()` w/o mapping = silent loss — audit the denylist block)
- Routing must be finite: flat `{vendor}` default; optional typed/grouped success routes; `{vendor}-other` fallback; NEVER `-unknown`.

## CSV

General **+**:
- Template: `vrl-templates.md` heading **"CSV Template"**
- Positional fields; range-check typed fields (#7); #176 (`del()` w/o mapping = silent loss — audit the denylist block). Mostly General — few CSV-only rules.

---

## Multi-format / hybrid

- **Dispatcher** (CEF+KV, CEF+Syslog): read BOTH format sections. File naming `{vendor}-{f1}+{f2}.vrl` (#5, #72).
- **JSON-over-syslog** (`parse_syslog()` primary, JSON payload secondary): read Syslog + JSON; see #124 exceptions (kaspersky-security-center; deprecated kaspersky compatibility, fortisiem).
- **Collector-envelope → pre-parsed syslog object → JSON body**: use the JSON-template hybrid variant; preserve every selected-inner header, enforce inner-over-outer precedence, test conflicting metadata, permit at most one extra structural JSON-string unwrap.
