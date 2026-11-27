---
description: VRL syntax gotchas, abort operator rules, data fidelity rules, field fabrication rules
---

# VRL Syntax & Rules Reference

> 📋 Extracted from `/log-to-vrl` workflow. Read this for VRL coding rules.

## 📑 Section Index

> Navigasi hemat token (detail: `.ai/token-optimization.md` Part B). **Jangan baca file penuh (~46K token).** File ini concern-indexed — lompat cepat: `grep -n "concern #N"`, lalu baca ±25 baris di sekitarnya. Tanpa concern#, grep keyword heading.

- 🔥 VRL Syntax Gotchas
- Root Overwrite Anti-Pattern (`. = parse_json!(.message)`)
- VRL Performance Patterns (lesson learned)
- `!` vs tanpa `!` (concern #129)
- `event.outcome` DEPRECATED (concern #87)
- Field "Ngide" / Regex nested quotes / `parse_cef` trailing delimiter leak
- 📅 Timestamp — timezone analysis sebelum parse
- Truncated CEF repair · `.host` → `observer.ip`/`observer.hostname`
- `object!()` / `array!()` after parse_* → E620 (concern #109)
- `is_array()`/`is_object()` guard (concern #109)
- Path-type narrowing after self-assign (concern #161)
- `del()` inside type guard (concern #162) · `to_string!()` crash on array (concern #167)
- Index template `index_patterns` must cover `index_name` (concern #166)
- `to_int!(length())` → E620 · `parse_timestamp` 2-arg → E106 · fallible arg → E630
- `translate_custom_fields` never del() (concern #131) · duplicate csN labels
- CEF epoch ms division float · office hours uses event ts not `@timestamp`
- VRL regex no lookahead/lookbehind (E101) · `get()` fallible (E103)
- 🎯 Smart Severity Routing (concern #54/#87/#91)
- ISO 8601 Z literal gotcha (concern #67) · ⏰ Timezone Assessment (concern #58)
- Null for empty-string fields (concern #59)
- Vars assigned only in if/else → E701 (concern #158)
- `downcase()` field names not values (concern #64) · vendor severity scale (concern #65)
- Deprecated delete `event.original` for traffic logs (concern #66) · PAN-OS Direct CEF quirks
- `del()` order: copy BEFORE allowed cleanup/delete · JSON flatten nested after merge (concern #120)
- Section 2 adapter layer (concern #71) · restore `.event.original` after merge (concern #73)
- Office hours null guard (concern #74) · multi-pass regex (concern #75)
- `is_nullish()` vs `!= null` (concern #76) · CEF cnN/csNLabel order (concern #78)
- 🚫 Data Fidelity Rule (concern #87) ⭐ · 🎯 Pre-Gen IP/Port analysis (concern #88) ⭐
- Trailing empty `Key=` quote (concern #89) · declarative array+loop ECS (concern #92)
- Dynamic delete array (concern #93) · `includes()` long OR (concern #95)
- Timestamp fallback loop (concern #96) · dead null no-op (concern #97)
- Office hours null-safe (concern #98) · file consolidation (concern #99)
- Index template must update with parser (concern #100) · changelog discipline (concern #101)
- Syslog pre-gen assessment (concern #102) · research-first protocol (concern #103)
- Duplicate field value detection (concern #104) · rule.name purity (concern #105)
- Snake_case camelCase boundary split (concern #43) · JSON-in-CEF (concern #106)
- 📡 Syslog header extraction (concern #107) · ⏰ Timestamp hierarchy (concern #108)
- IP validation before ES sink (concern #110) · standardized section numbering (concern #111)
- Parser optimization boolean/KV/map_values (concern #116-#118)
- 🔄 Syslog routing & fallback (concern #125) · `parse_syslog()` vs regex (concern #127)
- rule.name vs event.action (concern #128) · post-parse field sanity check (concern #126)
- KV parsing safety `parse_key_value()` (concern #142) · pre-extract problematic KV (concern #143)

## 🔥 VRL Syntax Gotchas

```vrl
# ❌ WRONG - else di baris BARU (terpisah dari })
if x == 1 { .foo = "a" }
else if x == 2 { .foo = "b" }     # E203! else harus di baris yang sama dengan }

# ❌ WRONG - else di baris BARU (multi-line body)
if x == 1 {
    .foo = "a"
}
else if x == 2 {                    # E203! ada newline antara } dan else
    .foo = "b"
}

# ✅ CORRECT - } else if { di baris yang sama (multi-line body)
if x == 1 {
    .foo = "a"
} else if x == 2 {
    .foo = "b"
}

# ✅ CORRECT - single-line (OK untuk simple cases)
if x == 1 { .foo = "a" } else { .foo = "b" }

# ❌ WRONG - pakai ?? langsung pada field path
.source.ip = .src ?? "0.0.0.0"

# ✅ CORRECT - pakai if exists
if exists(.src) { .source.ip = .src } else { .source.ip = "0.0.0.0" }

# ✅ ALSO CORRECT (concern #129) - ?? ALLOWED for fallible string() coalescing
_val = string(.field) ?? ""   # fallible string() + ?? = cross-version safe

# ❌ WRONG - for_each dengan deep parameter
for_each(., deep: false) -> |k, v| { ... }

# ✅ CORRECT - for_each hanya 1 argument
all_keys = keys(.)
for_each(all_keys) -> |_i, k| { ... }

# ❌ WRONG - pakai ! pada error object (already infallible)
.parse_error = "Failed: " + to_string!(err)

# ✅ CORRECT - tanpa ! karena error object infallible
.parse_error = "Failed: " + to_string(err)

# ⚠️ for_each: ! depends on source array type (concern #132)
# split()/keys() → [string] → to_string(_v) tanpa !
# parse_csv()/JSON → [any] → to_string!(_v) dengan !
for_each(split(str, " ")) -> |_i, v| { x = to_string(v) }   # ✅ split → string
for_each(csv_fields) -> |_i, v| { x = to_string!(v) }        # ✅ csv → any

# ⚠️ CONTEXT MATTERS (concern #129 — cross-version compat):
# After merge(., parsed) → fields ARE typed on 0.36.0 → string!() = E620
# Use string(.field) ?? "" pattern instead:
if exists(.process_id) { .process.pid = string(.process_id) ?? "" }
_name = string(.name) ?? ""   # ← post-merge field, use ?? pattern

# KEEP string!() ONLY for: raw .message, .host, split() array elements
original_msg = string!(.message)   # ← raw input, type "any", needs !
_part = string!(parts[0])          # ← split result, type "any", needs !

# ❌ WRONG - unused variable (E900 warning di production)
syslog_header = string!(parts[0]) + "]"  # assigned but never read

# ✅ CORRECT - hapus variable yang nggak dipake, atau pakai _ prefix

# ❌ WRONG - merge! causes E620 when parsed type unknown
. = merge!(., parsed, deep: true)

# ✅ CORRECT — cast to object first, then merge (infallible)
parsed_obj = object!(parsed)
. = merge(., parsed_obj, deep: true)

# ❌ WRONG - variable sebagai array index (E203)
_steps = array!(.provisioningSteps)
_len = length(_steps)
_last = _steps[_len - 1]              # E203! VRL hanya terima integer literal

# ✅ CORRECT — pakai get() untuk dynamic array index
_last_val, _last_err = get(_steps, [_len - 1])
if _last_err == null && is_object(_last_val) {
    _last = object!(_last_val)
}

# ❌ WRONG - else if di baris baru INSIDE map_values closure (E203)
. = map_values(., recursive: true) -> |value| {
    if is_string(value) { null }
    else if is_boolean(value) { "true" }   # E203! else harus satu baris
    else { value }
}

# ✅ CORRECT — seluruh if/else if/else SATU BARIS di dalam closure
. = map_values(., recursive: true) -> |value| {
    if is_string(value) { null } else if is_boolean(value) { "true" } else { value }
}
# NOTE: ini KHUSUS closure (map_values, map_keys, for_each).
# Di luar closure, } else if { di baris baru BOLEH asal } dan else di baris sama.
```

---

## ⚠️ Root Overwrite Anti-Pattern — Parse Layers Without Losing Selected Metadata

**JANGAN** assign `parse_json()` langsung ke root (`.`). Root overwrite can silently remove metadata still needed for routing/observability. But collector envelope fields are not automatically part of vendor raw data: select the payload boundary first.

```vrl
# ❌ FATAL — root metadata disappears before selection/mapping
. = parse_json!(.message)

# ✅ Direct JSON: parse working copy, merge only the selected vendor object
original_msg = string!(.message)
parsed, err = parse_json(original_msg)
if err == null {
    . = merge(., object(parsed) ?? {}, deep: true)
    .event.original = original_msg
}

# ✅ Collector envelope containing a pre-parsed transport/vendor object
_input = .
if !exists(.appname) && exists(.message) && is_string(.message) {
    _embedded, _embedded_err = parse_json(.message)
    if _embedded_err == null && is_object(_embedded) { _input = _embedded }
}
.event.original = encode_json(_input)
# Map useful collector metadata separately before cleanup, e.g. file → log.file.path.
```

**Rules:**
- Walk collector envelope → embedded/pre-parsed transport object → vendor body one layer at a time.
- `event.original` stores the innermost complete record selected for parsing, not collector-only `file`/`host` metadata.
- Preserve useful collector metadata separately; do not merge it into vendor raw.
- Restore `.event.original` after any merge that can clobber `.event`.
- JSON body may start with BOM/null bytes even when its parent object parsed successfully; sanitize every JSON working copy.

---

## ⚡ VRL Performance Patterns (Lesson Learned)

### Pattern #118: Merge compact + map_values into single pass

**Before** (2 full recursive tree walks):
```vrl
. = compact(., recursive: true, string: true)   # walk 1: remove nulls + empty strings
. = map_values(., recursive: true) -> |value| {  # walk 2: bool→string
    if is_boolean(value) { if value == true { "true" } else { "false" } } else { value }
}
```

**After** (1 map_values + 1 compact, tapi map_values sekarang juga handle empty→null):
```vrl
. = map_values(., recursive: true) -> |value| {
    if is_string(value) { _s = string!(value); if _s == "" { null } else { value } } else if is_boolean(value) { if value == true { "true" } else { "false" } } else { value }
}
. = compact(., recursive: true)
```
> NOTE: `compact()` tanpa `string: true` — karena empty strings sudah di-convert ke null oleh map_values.

**Applicable**: Semua JSON parsers yang punya `map_values` bool→string (concern #116). CEF/KV/syslog parsers SKIP — mereka ga punya `map_values`.

### Pattern: Direct get() vs loop for last element

**Before** (O(n) — loop semua):
```vrl
for_each(_steps) -> |_i, _step| { _last = to_string!(_step.name) }
```

**After** (O(1) — direct access):
```vrl
_last_val, _err = get(_steps, [length(_steps) - 1])
```

### Benchmark methodology

- Jalankan `./test-vrl.sh` minimal **3x**, buang run pertama (cold cache/compile)
- Ambil **average dari run 2-5** sebagai stable number
- `test-vrl.sh` dengan `{"message":"{}"}` → measures **baseline overhead** (compile + boilerplate)
- Real log samples akan lebih berat karena parsing logic jalan penuh
- Duration sangat volatile ±30% tergantung system load — bandingkan trend, bukan angka exact

### Performance ceiling — apa yang TIDAK bisa dioptimize

| Component | ~Cost | Fixable? |
|-----------|-------|----------|
| VRL compile (per program) | 30-50ms | ❌ Fixed overhead, amortized in production |
| `parse_cef()`/`parse_json()` | 5-15ms | ❌ Native function |
| `for_each` + regex per item | 2-5ms/item | ⚠️ Reduce regex count, tapi loop = necessary |
| `map_keys(recursive)` | 5-10ms | ❌ Necessary for snake_case |
| `compact(recursive)` | 3-8ms | ❌ Necessary cleanup |
| `format_timestamp` | 2-3ms | ❌ Necessary |
| if/else routing (big parsers) | 1-3ms | ❌ Necessary logic |

> **Implikasi**: Parser 250+ LOC dengan complex routing (SentinelOne 1000L, PaloAlto 670L) akan selalu >100ms. Itu bukan waste — itu necessary complexity.

### Dead code checklist — WAJIB audit setelah refactor/optimize

Common dead code patterns yang harus di-grep dan hapus:

| Pattern | Where | Why dead |
|---------|-------|----------|
| `if exists(.syslog_timestamp) { .timestamp = .syslog_timestamp }` | JSON parsers | JSON API = no syslog header, `.syslog_timestamp` never exists → condition never true → dead branch |
| `if exists(.syslog_hostname)` / `if exists(.syslog_ip)` | JSON parsers | Same — syslog fields only exist di syslog parsers |
| Standalone `null` statement | Post-refactor (concern #97) | Leftover dari removed field assignments di if/else blocks |
| `map_values` bool→string | CEF/KV/syslog parsers | `parse_cef()`/`parse_key_value()` never produce booleans (concern #116) |
| `compact(string: true)` + separate `map_values` empty→null | Any parser | Redundant — pick one (concern #112/#118) |
| `del(.field)` for field that was never set | Post-refactor | `del()` on non-existent field = wasted call |

**Audit command**:
```bash
# Dead syslog_timestamp code in JSON parsers
grep -rn "if exists.*syslog_timestamp" vrl-parsers/*-json.vrl

# Orphan null statements
grep -rn "^\s*null$" vrl-parsers/**/*.vrl

# map_values in non-JSON parsers
for f in $(grep -rl "map_values" vrl-parsers/**/*.vrl); do
  if ! grep -q "parse_json" "$f"; then echo "SUSPECT: $f"; fi
done
```

> **Rule**: Comment `# JSON parser — no syslog_timestamp (concern #121)` di Section 8 = OK (documents intent). Tapi actual `if exists(.syslog_timestamp)` code block di JSON parser = DEAD CODE → hapus.

---

## 📌 Kapan pakai `!` vs tanpa `!`? (REVISED — concern #129)

> ⚠️ Vector 0.36.0 = STRICT (E620 on typed fields). Vector 0.54.0 = lenient (no-op).
> **Target 0.36.0** for cross-version safety.

| Situasi | Pakai `!`? | Contoh |
|---------|------------|--------|
| Raw `.message`/`.host` input (type "any") | ✅ **YA** | `string!(.message)` |
| `split()` array index access | ✅ **YA** | `string!(parts[0])` (bounds check = fallible) |
| `for_each` element from array of "any" | ✅ **YA** | `to_string!(_v)` (e.g. csv_fields, JSON arrays) |
| `for_each` element from `split()`/`keys()` | ❌ **TIDAK** | `to_string(_v)` (element type = string) |
| Field AFTER `merge(., parsed)` | ❌ **TIDAK** | `string(.field) ?? ""` |
| Field from `parse_regex()` capture | ❌ **TIDAK** | `string(_m.ip) ?? ""` (already string) |
| Error object | ❌ **TIDAK** | `to_string(err)` |
| Value di-guard `if is_string()`/`is_object()` | ❌ **TIDAK** | `string(val) ?? ""` |
| `downcase` on post-merge field | ❌ **TIDAK** | `downcase(string(.field) ?? "")` |

---

## ~~📌 Kapan pakai `event.outcome`?~~ ⚠️ BLACKLISTED (concern #87)

> **BLACKLISTED TOTAL** — `event.outcome` JANGAN PERNAH dipakai di parser manapun.
>
> **Alasan**: ECS `event.outcome` hanya allows 3 values: `success`/`failure`/`unknown`. Vendor tidak kirim persis string itu — mereka kirim `active`/`closed`/`new`/`resolved`/`inProgress` dll. Direct map = non-standard ECS values = misleading (looks ECS but isn't).
>
> **Solusi**: vendor status/result → flat vendor field:
> - `incident.status = "active"` → `.incident_status = "active"` ✅
> - `alert.status = "resolved"` → `.alert_status = "resolved"` ✅
> - NEVER `.event.outcome = ...` ❌
>
> Lihat **Data Fidelity Rule (concern #87)** di bawah untuk full list.

---

## 📌 Field yang "Ngide" (JANGAN DITIRU!)

> ⚠️ Kalau datanya nggak ada di log, **JANGAN bikin field-nya**!

**❌ SALAH:** hardcode fallback (`rule.name = "Unknown"`), derive dari gabungan field (`join([category, action])`), map syslog tag ke `process.name`, map message ID ke `process.pid`, hardcode `threat.framework`, **manual ECS taxonomy** (`event.outcome`/`event.category`/`event.type`/`event.kind`/`event.severity_class` — see concern #87)

**✅ BOLEH:** `observer.vendor/product` (mandatory parser identifiers on success and failure; assign outside success guards, after raw merges and subject to namespace compatibility), `ecs.version` (standard), derive dari data log (`event.dataset = "crowdstrike." + .type`), konversi standar RFC 5424

---

## 📌 Regex Nested Quotes — Jangan Pakai `[^"]*`

`[^"]*` berhenti di **karakter `"` pertama** — berbahaya kalau field value punya inner escaped quotes.

```vrl
# ❌ SALAH — berhenti di inner \" (truncate value)
r' msg="(?P<val>[^"]*)"'

# ✅ BENAR — handle escaped chars dengan lookahead
r' msg="(?P<val>(?:[^"\\]|\\.)*)"'
# [^"\\]  = karakter apapun selain " dan \
# |\\.    = atau backslash diikuti apapun (escaped char)
```

**Kapan penting:** CEF `msg="..."` yang berisi field nama file/path dengan escaped quotes, JSON nested string, syslog free text.

---

## 📌 `parse_cef` Trailing Delimiter Leak

Field yang langsung **sebelum** `msg="..."` dalam CEF bisa mendapat trailing `"` karena `parse_cef` memakai `msg` value sebagai delimiter context.

```vrl
# CEF raw: sha1=abc123 msg="FV-xxx submitted file. fname=\"Attachment\""
# parse_cef result: .sha1 = "abc123\""  ← trailing " bocor!

# ✅ Fix: strip trailing " setelah extraction
if exists(.sha1) {
    .file.hash.sha1 = replace(string!(.sha1), r'"$', "")
}
if exists(.sha256) {
    .file.hash.sha256 = replace(string!(.sha256), r'"$', "")
}
```

**Rule:** Selalu strip field hash/string yang posisinya persis sebelum `msg=` di CEF log.

---

## 📅 Timestamp — Analisa Timezone SEBELUM Parse

> ⚠️ **WAJIB** cek timezone log sebelum nulis konversi timestamp. Double-offset (+7 dua kali) = timestamp 7 jam ke depan di Kibana.

### Decision Tree

```
Log timestamp punya explicit offset? (e.g. "+07:00", "+0000")
├── YA → parse_syslog/parse_timestamp handle otomatis ✅
│         Kibana tampilkan benar karena timezone encoded.
│
├── Pakai literal "Z" suffix? (ISO 8601 UTC)
│   → ⚠️ JANGAN pakai literal Z di format string! (concern #67)
│   → replace(str, "Z", "+0000") + %z → force UTC interpretation
│   → Detail: section "ISO 8601 Z Literal Gotcha" di bawah
│
└── TIDAK (bare timestamp: "Mar 13 11:28:50", "2026-03-13T11:28:50")
    │
    ├── Device configured UTC? → parse as UTC, Kibana +7 → 18:28 ✅ BENAR
    │
    └── Device configured WIB (+7)?
        → parse_syslog/parse_timestamp anggap UTC (11:28 UTC)
        → Kibana +7 → 18:28 WIB ← SALAH, harusnya 11:28 WIB
        → Timestamp jadi 7 JAM KE DEPAN 🔴

        FIX: Gunakan epoch timestamp (eventtime) jika tersedia, atau append
             offset numerik eksplisit + parse pakai %z (parse_timestamp TIDAK
             punya arg timezone — WIB = fixed +0700, no DST):
             parse_timestamp(ts + " +0700", "%Y-%m-%dT%H:%M:%S %z")
```

### Cara Analisa Log

```
1. Cek apakah ada field epoch:
   ✅ FortiGate: FTNTFGTeventtime (nanoseconds, selalu UTC)
   ✅ FortiWeb: deviceCustomDate1 (datetime, sudah WIB)
   → Gunakan epoch/authoritative field, BUKAN syslog header

2. Cek format syslog header:
   "2026-03-13T11:28:50+07:00" → ada +07:00 → aman, parse_syslog OK
   "2026-03-13T11:28:50Z"      → ada Z (UTC) → aman
   "Mar 13 11:28:50"           → TIDAK ada offset → BERBAHAYA
   "2026-03-13T11:28:50"       → TIDAK ada offset → BERBAHAYA

3. Jika terpaksa pakai syslog header tanpa offset:
   Cek log vendor documentation → apakah device kirim UTC atau local?
   FortiGate: kirim WIB local → parse_syslog → UTC → +7 di Kibana = SALAH

4. @timestamp vs timestamp:
   @timestamp = Kibana primary time field (tampil di Time column)
   now()      = UTC ingestion time → Kibana apply +7 untuk tampilkan WIB
   Jika Kibana column tampil UTC (bukan WIB) → set timezone di Kibana:
   Stack Management → Advanced Settings → Timezone → Asia/Jakarta
```

### Pattern yang Benar

```vrl
# ✅ Paling aman: gunakan epoch nanoseconds sebagai authoritative timestamp
if exists(.eventtime) {
    eventtime_ns = to_int!(.eventtime)
    eventtime_secs = to_int(eventtime_ns / 1000000000)
    .eventtime = from_unix_timestamp!(eventtime_secs, unit: "seconds")
    # Override syslog header timestamp dengan eventtime (selalu UTC)
    .timestamp = .eventtime
}

# ✅ Jika tahu device kirim local time (WIB) tanpa offset, append offset eksplisit + %z
# ⚠️ parse_timestamp() VRL cuma terima 2 arg (value, format) — TIDAK ada arg timezone.
#    Lewat arg ke-3 = error E106 "too many function arguments" → config gagal compile.
ts, err = parse_timestamp(ts_str + " +0700", "%Y-%m-%dT%H:%M:%S %z")
# WIB = fixed +0700 (no DST); %z parse hasil store sebagai UTC internally ✅

# ❌ SALAH — bare timestamp tanpa explicit TZ treated as UTC oleh parse_syslog/parse_timestamp
parse_syslog(header)  # jika device kirim WIB → tersimpan sebagai UTC → Kibana +7 → double offset

# @timestamp = now() untuk ingestion time (UTC). Kibana dengan timezone Asia/Jakarta
# akan tampilkan sebagai WIB di semua column ✅
.\"@timestamp\" = now()
```

---

### 🧪 Verified: FortiGate `eventtime` = UTC Epoch (Bukan WIB)

Dari analisa log sample nyata:
```
Log: eventtime=1773376567222476419
     syslog header: "Mar 13 11:36:07" (WIB local, no offset)
     tz=+0700 (device timezone)

Konversi:
  1773376567222476419 ns / 1e9 = 1773376567 seconds
  → 2026-03-13T04:36:07 UTC = 11:36:07 WIB ✅ MATCH dengan syslog header!
```

**Kesimpulan yang terbukti:**

| Source | Stored di ES | Kibana UTC | Kibana Asia/Jakarta |
|--------|-------------|------------|---------------------|
| Syslog header `"Mar 13 11:36:07"` (WIB, no offset) | `11:36 UTC` ❌ | `11:36` (tampak benar) | `18:36 WIB` ← 7h ke depan |
| `eventtime` nanoseconds | `04:36 UTC` ✅ | `04:36` ("kurang 7") | `11:36 WIB` ← benar |
| `now()` ingestion | `~05:03 UTC` ✅ | `~05:03` | `~12:03 WIB` ← benar |

> **Trap klasik:** Di Kibana UTC mode, syslog header WIB stored-as-UTC "tampak benar" (11:36 UTC = 11:36 WIB local). Setelah switch ke Kibana Asia/Jakarta → jadi 18:36 WIB (7h ke depan). `eventtime` yang tadinya "kurang 7" ternyata yang BENAR.

---

### ⚠️ VRL Fix Tidak Retroaktif — Events Lama Tetap Salah

Setelah fix timestamp di VRL/Vector:
- **Events lama** di ES: masih simpan timestamp salah → tampil 7h ahead
- **Events baru** (setelah Vector reload): simpan timestamp benar ✅

```bash
# WAJIB reload Vector setelah update VRL
sudo systemctl reload vector
# atau restart jika reload tidak support
sudo systemctl restart vector
```

Events lama perlu di-reindex atau dibiarkan (tergantung kebutuhan audit).

---

### ⚠️ CEF Double Field — `tz=` Muncul Dua Kali

FortiGate event log bisa punya field duplikat karena satu di extension dan satu di dalam `msg=` content:

```
...tz=+0700 ... msg=Fortigate scheduled update ... tz="+0000"
```

`parse_cef` akan melihat **dua `tz=`** — nilai yang terakhir (`+0000`) akan override yang pertama (`+0700`). Kalau kamu pakai field `tz` untuk konversi timezone, pastikan ambil dari yang pertama sebelum CEF parse, atau ignore field `tz` dan pakai `eventtime` epoch saja.

---

### ⚠️ `parse_csv()` — Return Type adalah `array<string>`, BUKAN `array<array<string>>`

**Lesson learned dari: PAN-OS CSV parser (2026-03-26)**

Banyak bahasa punya fungsi CSV parser yang return array-of-arrays (rows × columns). **VRL `parse_csv()` berbeda** — ia mengembalikan **satu flat array of strings** untuk satu baris input:

```vrl
# ✅ BENAR — langsung dapat array field
csv_fields, err = parse_csv(csv_payload)
# csv_fields = ["1", "2026/03/25 22:23:55", "024101008194", "CONFIG", ...]

# ❌ SALAH — rows[0] adalah string bukan array
_csv_rows, err = parse_csv(csv_payload)
csv_fields = array!(_csv_rows[0])   # ERROR: expected array, got string
```

**Kenapa berguna?** `parse_csv()` handle **quoted commas** secara otomatis — `"Microsoft Windows 10 Pro , 64-bit"` tidak akan di-split di tengah. Gunakan ini sebagai pengganti `split(payload, ",")` untuk semua log format CSV.

---

### ⚠️ `else if` — Tidak Boleh Ada Blank Line Antara `}` dan `else if`

**E203 syntax error** muncul jika ada baris kosong antara penutup block dan `else if`:

```vrl
# ❌ SALAH — blank line menyebabkan E203
if _x == "a" {
    .foo = "a"
}
                    ← baris kosong ini bikin error!
else if _x == "b" {
    .foo = "b"
}

# ✅ BENAR — langsung sambung, tidak ada blank line
if _x == "a" {
    .foo = "a"
} else if _x == "b" {
    .foo = "b"
}
```

Berlaku juga untuk single-line style — `} else if` **harus di baris yang sama** dengan closing brace.

**Termasuk `else` biasa (bukan cuma `else if`):**

```vrl
# ❌ SALAH — else di baris baru setelah short if body
if _err == null { .observer.ip = [_val] }
else { .observer.hostname = _val }

# ✅ BENAR — else di baris yang sama dengan }
if _err == null { .observer.ip = [_val] } else { .observer.hostname = _val }

# ✅ BENAR — multi-line style, } else { di baris yang sama
if _err == null {
    .observer.ip = [_val]
} else {
    .observer.hostname = _val
}
```

---

### ⚠️ `to_string()` di dalam `for_each` — Tergantung Source Array Type!

**CRITICAL: `!` (abort) rules inside `for_each` depend on the iterator element type.**

VRL infers element type from the source array:
- `split()` returns `[string]` → element is `string` → `to_string()` infallible → **JANGAN pakai `!`**
- `parse_csv()` / JSON arrays return `[any]` → element is `any` → `to_string()` fallible → **WAJIB pakai `!`**
- Array index access (`_parts[0]`) → fallible (bounds check) → **WAJIB pakai `!`**

```vrl
# ── Source: split() → [string] ──────────────────────

# ❌ SALAH — E620: can't abort infallible function
for_each(split(str, " ")) -> |_i, _v| {
    _s = to_string!(_v)     # _v already string!
}

# ✅ BENAR — tanpa ! karena split() → [string]
for_each(split(str, " ")) -> |_i, _v| {
    _s = to_string(_v)      # infallible
}

# ── Source: parse_csv() / JSON array → [any] ────────

# ❌ SALAH — E103: unhandled fallible assignment
for_each(csv_fields) -> |_i, _v| {
    _s = to_string(_v)      # _v is 'any' → fallible
}

# ✅ BENAR — pakai ! karena element type is 'any'
for_each(csv_fields) -> |_i, _v| {
    _s = to_string!(_v)
}

# ── Array index access (always fallible) ─────────────

# ✅ BENAR — index access bisa out-of-bounds
_parts = split(str, "=", limit: 2)
if length(_parts) == 2 {
    _k = string!(_parts[0])   # index access = fallible → ! needed
    _v = string!(_parts[1])
}
```

**Quick cheat sheet:**

| Source | Element type | `to_string()` | `to_string!()` |
|--------|-------------|---------------|----------------|
| `split()` iterator | `string` | ✅ | ❌ E620 |
| `parse_csv()` iterator | `any` | ❌ E103 | ✅ |
| `keys()` iterator | `string` | ✅ | ❌ E620 |
| JSON array iterator | `any` | ❌ E103 | ✅ |
| Array index `_arr[0]` | fallible | ❌ E103 | ✅ |

---

### ✅ Pattern: HRT Auto-Scan untuk Multi-Type Log Parser

**Lesson learned dari: PAN-OS CSV parser (2026-03-26)**

Untuk log format yang punya banyak tipe (CONFIG, TRAFFIC, THREAT, SYSTEM, GLOBALPROTECT) dan **posisi High Resolution Timestamp berbeda-beda per tipe**, jangan hardcode index. Gunakan **auto-scan** — iterate semua field, ambil yang terakhir match format ISO 8601:

```vrl
# Auto-scan semua CSV field, ambil ISO timestamp terakhir yang ditemukan
_hrt_raw = ""
for_each(csv_fields) -> |_fi, _fv| {
    _fvs = to_string!(_fv)
    _fm, _fe = parse_regex(_fvs, r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}')
    if _fe == null { _hrt_raw = _fvs }   # keep overwriting → last match wins
}
if _hrt_raw != "" {
    _hrt_ts, _hrt_err = parse_timestamp(_hrt_raw, "%Y-%m-%dT%H:%M:%S%.f%z")
    if _hrt_err == null { .timestamp = _hrt_ts }
    .paloalto.high_res_timestamp = _hrt_raw
}
```

**Kenapa aman?** Di PAN-OS, `Generated Time` selalu format `YYYY/MM/DD HH:MM:SS` (slash, bukan dash) — tidak akan ikut terdeteksi. Hanya HRT yang pakai format ISO dengan `T` separator.

---

### ✅ Pattern: Validasi IPv4 untuk `observer.ip` dari Syslog Header

Syslog header field [1] bisa berisi hostname (seperti `PRDI-FW01.prodiadigital.com`) bukan IP. Selalu validasi dulu sebelum set ke `observer.ip`:

```vrl
_host_val = string!(syslog_parts[1])
if is_ipv4(_host_val) {
    .observer.ip = [_host_val]      # valid IPv4 → masuk array
} else {
    .observer.hostname = _host_val  # bukan IPv4 → simpan sebagai hostname
}
```

`is_ipv4()` adalah built-in VRL (infallible, native Rust IP parser). Lebih akurat dari regex karena validasi real IP range (regex lolosin `999.999.999.999`). Tanpa validasi → ES `mapper_parsing_exception`.

---

### ✅ Pattern: `is_nullish()` — Guard untuk Null/Empty/Placeholder

`is_nullish()` mendeteksi: `null`, `""`, `" "` (whitespace only), `"-"`. Cocok untuk syslog placeholder fields.

```vrl
# ❌ LAMA — verbose, miss "-" placeholder
if exists(.src_ip) && .src_ip != null && .src_ip != "" {
    .source.ip = string!(.src_ip)
}

# ✅ BARU — 1 check, cover semua edge case
if !is_nullish(.src_ip) {
    .source.ip = string!(.src_ip)
}
```

**Note:** `is_nullish()` infallible — aman dipanggil tanpa `!` atau `, err =`.

---

### ✅ Pattern: `map_keys()` + `filter()` — Bulk Key Operations

Lebih idiomatic dari `for_each` + `set!/remove!` loop.

```vrl
# Rename keys — e.g. strip vendor prefix
. = map_keys(.) -> |key| {
    if starts_with(key, "FTNTFGT") {
        downcase(replace(key, "FTNTFGT", ""))
    } else { key }
}

# Remove keys by pattern — e.g. remove all CEF label keys
. = object!(filter(.) -> |key, _value| {
    !ends_with(key, "Label")
})
```

**Caveats:**
- `map_keys()` hanya rename root-level keys (tidak recursive)
- `filter()` returns `value` type — wrap dengan `object!()` jika assign ke `.`
- Kedua fungsi infallible — jangan pakai `!`

---

### ✅ Pattern: `compact()` — Post-Merge Null/Empty Cleanup

> ⚠️ **REVISED** by concern #89/#90/#112: `compact(string: true)` sekarang jadi **preferred pattern** — removes nulls + empty strings in single native Rust pass. `map_values` empty→null + `compact()` legacy pattern masih valid tapi lebih lambat.

Remove null, empty string, empty array, empty object dalam 1 call.

```vrl
# ⚡ Option A (PREFERRED, concern #112): compact(string: true) — single native pass
# Removes nulls AND empty strings. No map_values needed.
. = compact(., recursive: true, string: true)

# Option B (LEGACY): map_values + compact — 2 recursive walks (slower)
# . = map_values(., recursive: true) -> |value| {
#     if is_string(value) { _s = string!(value); if _s == "" { null } else { value } } else { value }
# }
# . = compact(., recursive: true)   # removes null → field gone

# Option C: map_values ONLY (field null PRESERVED di output)
# Gunakan kalau null fields HARUS persist (concern #59, #89)
# . = map_values(., recursive: true) -> |value| {
#     if is_string(value) { _s = string!(value); if _s == "" { null } else { value } } else { value }
# }
# NO compact → null fields stay → schema consistent
```

**Decision**:
- **Option A** (default, PREFERRED): `compact(string: true)` — 1 native Rust pass, removes nulls + empty strings. Measured: ~15% CPU reduction vs Option B.
- **Option B** (legacy): still works, but 2 recursive tree walks — unnecessary overhead.
- **Option C**: gunakan kalau dashboard/query butuh field tertentu SELALU exist (concern #59)

> ⚠️ **CRITICAL**: VRL `compact()` default is `string: false` — does NOT remove empty strings! WAJIB explicitly pass `string: true` kalau mau empty strings juga dihapus. Tanpa ini, `""` fields leak ke OpenSearch.

**Timing penting:**
1. `merge()` → raw fields masuk root (banyak null/empty)
2. ECS mapping → copy values ke ECS paths
3. **`compact(string: true)` ← DISINI** — removes empty strings + nulls in 1 pass
4. Defaults → set `0.0.0.0`, port `0`, etc.
5. Boolean convert + cleanup

---

### ✅ Pattern: `is_json()` — Format Detection

Untuk multi-format parser, lebih robust dari `starts_with("{")`:

```vrl
# ❌ LAMA — false positive kalau ada "{" di tengah non-JSON
if starts_with(original_msg, "{") {
    parsed, err = parse_json(original_msg)
}

# ✅ BARU — validasi actual JSON structure
if is_json(original_msg, variant: "object") {
    parsed, err = parse_json(original_msg)
}
```

**Variants:** `"object"`, `"array"`, `"string"`, `"bool"`, `"null"`, `"number"` atau tanpa variant (any valid JSON).

---

### ⚠️ Dynamic Array Index — Computed Expression Tidak Bisa di `[]`

**Lesson learned dari: Sangfor CEF+JSON parser (2026-04-07)**

VRL **tidak support** expression di dalam array bracket. `array[length(array) - 1]` akan E203 syntax error:

```vrl
# ❌ SALAH — computed expression di dalam []
_parts = split(msg, "\"field\":")
_last = string!(_parts[length(_parts) - 1])   # E203: syntax error!

# ❌ SALAH — variable index
_idx = length(_parts) - 1
_last = string!(_parts[_idx])                  # E203: syntax error!

# ✅ BENAR — gunakan for_each untuk ambil element terakhir
_last = ""
for_each(_parts) -> |_i, _v| {
    _last = to_string(_v)     # split() → [string] → tanpa ! (concern #132)
}
# _last sekarang berisi element terakhir dari array

# ✅ BENAR — kalau yakin cuma 2 element, pakai fixed index
_parts = split(msg, "\"field\":", limit: 2)
if length(_parts) >= 2 {
    _last = string!(_parts[1])
}
```

**Rule:** VRL array index HARUS literal integer (0, 1, 2, ...) atau negatif tetap (-1, -2). Tidak bisa pakai variable atau expression.

---

### ✅ Pattern: Fragment/Split Log Handling (Syslog Transport)

**Lesson learned dari: Sangfor CEF+JSON parser (2026-04-07)**

Syslog messages yang melebihi MTU (biasanya 8192 bytes) akan dipotong oleh transport layer. Fragment yang sampai **tidak punya format marker** (e.g. tidak ada `CEF:`, tidak ada JSON opening `{`). Parser harus attempt **best-effort extraction** dari fragment, BUKAN langsung gagal.

```vrl
# Fragment biasanya punya trailing JSON fields di akhir message:
# ...garbage data...","dev_col_area":"Indonesia","threat_type":"Rule",...,"vxlan_id":"4110"}

# ✅ Pattern: cari field anchor, extract trailing JSON
if contains(original_msg, "\"known_field\":") {
    _tail_parts = split(original_msg, "\"known_field\":")
    _last_tail = ""
    for_each(_tail_parts) -> |_i, _v| {
        _last_tail = to_string(_v)    # split() → [string] → tanpa ! (concern #132)
    }
    _tail_json = "{\"known_field\":" + _last_tail
    _frag, _frag_err = parse_json(_tail_json)
    if _frag_err == null {
        .vendor = object!(_frag)
        .vendor.is_fragment = "true"
        .index_name = "vendor-security"
    }
}
```

**Key rules:**
1. **Syslog header masih ada** — timestamp + observer IP tetap bisa di-extract
2. **Pilih anchor field** yang HANYA muncul di clean (non-escaped) JSON portion (e.g. `dev_col_area`, field terakhir yang jarang di-escape)
3. **Mark fragment** dengan `{vendor}.is_fragment = "true"` supaya bisa difilter di Kibana
4. **Jangan skip fragment** — user expect SEMUA sample bisa ke-parse, minimal partial

---

## 12. Truncated CEF Repair

Syslog transport potong message besar di ~8KB. CEF header intact tapi JSON extension terpotong (biasanya di `raw_log` field yang berisi deeply nested JSON).

```vrl
# ✅ Pattern: truncation repair sebelum parse_json
_json, _json_err = parse_json(_extension)

_is_truncated = false
if _json_err != null && contains(_extension, ",\"raw_log\":") {
    _trunc_parts = split(_extension, ",\"raw_log\":", limit: 2)
    _trunc_json = string!(_trunc_parts[0]) + "}"
    _json, _json_err = parse_json(_trunc_json)
    if _json_err == null { _is_truncated = true }
}

# Setelah repair berhasil, mark di vendor namespace
if _is_truncated {
    .vendor.is_truncated = "true"
}
```

**Key rules:**
1. **Coba parse_json dulu** — kalau berhasil, ga perlu repair
2. **Truncate sebelum `,"raw_log":`** — field ini paling sering kena potong karena berisi nested JSON besar
3. **Tambah `}`** untuk close JSON object
4. **Mark** dengan `{vendor}.is_truncated = "true"`
5. **Route ke index normal** — bukan centralized `failed-parse`, karena field penting (src, dst, rule, event) masih intact

---

## `.host` → `observer.ip` / `observer.hostname`

Vector syslog/TCP source otomatis set `.host` dari IP koneksi pengirim. Field ini HARUS di-extract ke `observer.ip` (jika IPv4) atau `observer.hostname` (jika bukan IP) **SEBELUM** `del(.host)`.

### Standard Pattern (cleanup section)

```vrl
# Preserve .host (Vector syslog source) → observer.ip / observer.hostname
if exists(.host) && is_string(.host) {
    # concern #129: cross-version safe pattern — string(.x) ?? "" works on
    # Vector 0.36.0 strict AND 0.54.0 lenient regardless of guard narrowing behavior
    _vector_host = string(.host) ?? ""
    if _vector_host != "" {
        if is_ipv4(_vector_host) {
            .observer.ip = [_vector_host]
        } else if !exists(.observer.hostname) {
            .observer.hostname = _vector_host
        }
    }
}
del(.host)
```

### Early Capture Pattern (for parsers that merge KV/JSON with `host=` field)

Jika parser melakukan `merge(., kv_obj)` dan KV data memiliki field `host=` (e.g. F5 HTTP host header), `.host` dari Vector akan ter-overwrite. Capture di awal:

```vrl
# --- Section 1 (after saving original message) ---
_vector_host = ""
if exists(.host) && is_string(.host) { _vector_host = string(.host) ?? "" }

# --- Section 7 (cleanup) ---
if _vector_host != "" {
    if is_ipv4(_vector_host) {
        .observer.ip = [_vector_host]
    } else if !exists(.observer.hostname) {
        .observer.hostname = _vector_host
    }
}
del(.host)
```

**Key rules:**
1. **Socket IPv4 wins for `observer.ip`** — always map valid Vector sender IP, even if parsed content set `observer.hostname`; they describe the same observer from complementary sources. Preserve a content-derived `observer.ip` only when the source semantics are proven stronger.
2. **`observer.ip` selalu array** — set `[_vector_host]` bukan plain string
3. **IPv4 validation** — gunakan `is_ipv4()` (built-in, infallible, validasi real IP range)
4. **Fallback ke `observer.hostname`** — jika bukan IPv4 (e.g. hostname FQDN)
5. **Early capture** — WAJIB jika parser merge KV/JSON yang bisa overwrite `.host`

---

## ⚠️ `object!()` setelah `parse_cef()` / `parse_key_value()` → E620

**Return type per parser — JANGAN ketuker:**

| Function | Return type | Wrapper yang benar |
|----------|-------------|--------------------|
| `parse_cef()` | `object` (statically known) | `object(parsed)` atau tanpa wrapper |
| `parse_key_value()` | `object` (statically known) | **tanpa wrapper** (`?? {}` → E651) |
| `parse_json()` | **`any`** (bisa string/array/number) | **WAJIB** `object(parsed) ?? {}` |

`parse_cef()` dan `parse_key_value()` mengembalikan value yang VRL sudah tahu type-nya **object**.
Memanggil `object!()` (dengan abort `!`) pada return value ini memicu **E620: can't abort infallible function**.

```vrl
# ❌ WRONG — E620
parsed, err = parse_cef(msg, translate_custom_fields: true)
parsed_obj = object!(parsed)   # object() sudah infallible di sini

# ✅ CORRECT — tanpa !
parsed, err = parse_cef(msg, translate_custom_fields: true)
parsed_obj = object(parsed)
```

**`parse_key_value()` — tidak butuh wrapper sama sekali:** return type sudah `object`, jadi `merge()` langsung infallible.

```vrl
_kv, _kv_err = parse_key_value(_body, key_value_delimiter: "=", field_delimiter: ", ")
if _kv_err == null {
    # ❌ WRONG — E620: object!() abort infallible
    . = merge(., object!(_kv), deep: true)
    # ❌ WRONG — E651: object() infallible → ?? unnecessary
    . = merge(., object(_kv) ?? {}, deep: true)
    # ✅ CORRECT — merge object langsung, tanpa wrapper
    . = merge(., _kv, deep: true)
}
```

> ⚠️ Beda dari `parse_json()`: hasil `parse_json()` bertipe `any` (bisa bukan object), jadi WAJIB `object(parsed) ?? {}` (concern #124 — bare `object(parsed)` = **E630** inline / **E103** separate; `object!()` = E620 risk di 0.36.0). Hasil `parse_key_value()` SELALU object → no wrapper (`?? {}` malah E651).

**Kapan pakai `object!()` vs `object()`:**
- `object!()` → **hindari**. Pada `any` dari `parse_json()` pakai `object(parsed) ?? {}` (E620 risk di 0.36.0 strict)
- `object()` → jika VRL sudah tahu return type adalah object (setelah `parse_cef`) — **tanpa** `parse_json`
- **tanpa wrapper** → kalau value sudah statically object (`parse_key_value`, `parse_cef` result)
- `parse_json()` → **selalu** `object(parsed) ?? {}` — return type `any`, bukan object (concern #124)

---

## ⚠️ `array!()` inside `for_each` → E620 (concern #109)

Inside `for_each(array_of_arrays)`, VRL statically infers the loop variable type.
Calling `array!(m)` on an already-inferred array triggers **E620: can't abort infallible function** on newer Vector versions.

```vrl
# ❌ WRONG — E620 on newer Vector (m already known as array)
_str_map = [["src", "source.ip"], ["dst", "destination.ip"]]
for_each(_str_map) -> |_, m| {
    _ma = array!(m)
    # ...
}

# ✅ CORRECT — tanpa !
for_each(_str_map) -> |_, m| {
    _ma = array(m)
    # ...
}
```

**Kapan pakai `array!()` vs `array()`:**
- `array!()` → hanya jika input bisa bukan array (e.g. `.field` dari event data)
- `array()` → jika VRL sudah infer type dari loop context (`for_each` over array of arrays)

**Safe inside `for_each`**: `string!(_ma[0])` (index access = fallible), `object!(.field)` (event field = any).
**⚠️ NOT safe if source is `split()`/`keys()`**: `to_string!(_val)` triggers E620 because element type is `string`, not `any`. Use `to_string(_val)` instead. See cheat sheet in "for_each — Tergantung Source Array Type" section above.

---

## ⚠️ `if is_array()` / `if is_object()` GUARD — extract via `array!()`/`object!()` (concern #109, REVISED 2026-05-29)

**Cross-version reality (empirically verified Vector 0.54.0)**: type guard `if is_array(.x)` / `if is_object(.x)` does **NOT** reliably narrow the field type for downstream usage. Local variable assigned via `_beh = .behaviors` inside the guard still carries type `any` → calls like `length(_beh)`, indexing, member access **fail E103** because VRL can't prove the input is array/object.

```vrl
# ❌ WRONG — E103: _beh stays type "any", length() can't verify it's array
if exists(.behaviors) && is_array(.behaviors) {
    _beh = .behaviors          # _beh = any (NOT narrowed)
    .behavior_count = length(_beh)   # E103: argument type is not array/object/string
}

# ✅ CORRECT — extract via array!()/object!(), get a properly-typed local
if exists(.behaviors) && is_array(.behaviors) {
    _beh = array!(.behaviors)        # _beh = array
    .behavior_count = length(_beh)   # ✅ length() infallible on array
    if length(_beh) > 0 { _first = object!(_beh[0]) }
}

# ✅ INLINE form — same idea without local var
if exists(.behaviors) && is_array(.behaviors) {
    .behavior_count = length(array!(.behaviors))
}
```

**Why `array!()`/`object!()` is safe even on Vector 0.36.0 strict**: `.field` from user event data carries type `any` (not narrowed by `is_array` guard the way earlier doc claimed). On type "any", `array!()` is **fallible** → no E620 abort-infallible. The `!` here is real fallible coercion, not no-op.

**⚠️ Verification command** (test on the EXACT Vector version targeted in production):
```bash
$HOME/.vector/bin/vector vrl --input /tmp/one.json --program path/to/parser.vrl --print-object 2>&1
```
Local `./test-vrl.sh` historically suppressed stderr — always run `vector vrl` directly when debugging type errors.

**Other guard rules** (unchanged):
- `if exists(.x) { array!(.x) }` → `.x` type `any` → `array!()` fallible → ✅ OK
- ⚠️ JANGAN `array(.x) ?? []` di dalam `is_array()` guard pada beberapa versi → `??` di atas infallible-or-typed-array bisa trigger **E651**. Pakai `array!(.x)` extraction yang sudah proven cross-version.
- Real-world reference parsers: [cybereason-json.vrl](../../vrl-parsers/cybereason/cybereason-json.vrl) lines 67-95, [crowdstrike-json.vrl](../../vrl-parsers/crowdstrike/crowdstrike-json.vrl) lines 360-374, [aws-cloudtrail-json.vrl](../../vrl-parsers/aws-cloudtrail/aws-cloudtrail-json.vrl), [cloudflare-json.vrl](../../vrl-parsers/cloudflare/cloudflare-json.vrl) lines 62-68.

---

## ⚠️ Path-Type Narrowing After Self-Assign (concern #161, 2026-05-30)

**Problem**: Strict Vector 0.36.0 narrows `.field` type **permanently** the moment you assign a typed (e.g. string) value to it. Any later fallible coercion call on the same `.field` becomes infallible → `??` triggers **E651**. The "universal cross-version" pattern from concern #129 (`string(.x) ?? ""`) **doesn't apply** here because it assumes `.x` keeps type `any`.

```vrl
# Earlier in the program (typed assignment narrows .module on 0.36.0):
_module = string(_p.module) ?? ""    # _module: string
.module = _module                     # .module narrowed to string on 0.36.0

# Much later in another `if` block:
# ❌ WRONG — on Vector 0.36.0: to_string(.module) is now infallible → ?? unnecessary → E651
#            on Vector 0.54.0: to_string(.module) stays fallible → E630 if not handled
_module_lower = downcase(to_string(.module) ?? "")

# ❌ WRONG — same trap: string!() on narrowed string = abort-on-infallible → E620
_module_lower = downcase(string!(.module))
```

**Portable fix**: route through a **local variable** instead of via `.field`. Declare the var at top scope with a sensible default so it's always in scope AND stably typed.

```vrl
# At top of program, BEFORE any `if` block:
_parse_ok = false
_module = ""        # ← pre-declare with default; type stays "string"
_mnemonic = ""

# Inside parse block:
if !exists(.parse_error) {
    _module = string(_p.module) ?? ""        # reassign; _module: string
    _mnemonic = string(_p.mnemonic) ?? ""
    .module = _module
    .mnemonic = _mnemonic
    ...
}

# Downstream block:
if _parse_ok {
    _module_lower = downcase(_module)         # ✅ works on 0.36.0 + 0.54.0
    _mnemonic_str = _mnemonic                 # ✅ no coercion needed
    ...
}
```

**Why this works**: `_module` is typed `string` from its top-level default. Reassigning inside the `if` block keeps it `string`. VRL never has to re-narrow a path type → no E651/E620/E630.

**Triggers** (the "self-assign" pattern):
- `.module = _typed_var` then later `to_string(.module) ?? ""` or `string(.module) ?? ""`
- `.mnemonic = _typed_var` then later `.rule.name = to_string(.mnemonic)`
- `.type = _typed_var` then later `.subtype = downcase(string!(.type))`
- ANY field reassigned later via `string()`/`to_string()` after being set to a typed value.

**Rule of thumb**: if you assign `.field = _typed_var` and reuse `.field`'s value later in the SAME program, prefer carrying the value via the **local var** (`_typed_var`), not via the path (`.field`). The path is for output to downstream consumers, not for re-reading within the same parser.

**Reverse direction**: this is NOT a problem if the value originates from `merge()` (parsed object) — those fields stay type "any" because VRL can't narrow merge output. The narrowing only happens for explicit `. = X` self-assigns.

**Distinction from concern #129**: #129's `string(.x) ?? ""` pattern works for FIELDS THAT CAME FROM `merge()` or never been self-assigned. #161 covers the case where you've explicitly typed `.x` by assigning a typed local var to it. Use the local var directly in that case — don't go back through `.x`.

**Distinction from concern #158**: #158 covers "var assigned only in branches, undefined outside the if/else" (E701). #161 covers "path-narrowed type triggers infallible/coalesce conflict" (E620/E651/E630). Both share the **fix pattern**: pre-declare the var at outer scope with a default, then reassign inside branches.

**Applied**: 2026-05-30 — huawei-router-syslog.vrl v1.7, huawei-switch-syslog.vrl v1.7.

---

## ✅ Optional GeoIP Enrichment Pattern

Place after Section 5 IP sanitizer. `.source.ip` is already a string; use it directly.

```vrl
# Disabled by default: enable only when geoip_table is loaded and cost is acceptable.
# if .source.ip != "" && .source.ip != "0.0.0.0" && !match(.source.ip, r'^(10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[0-1])\.)') {
#     geo, geo_err = get_enrichment_table_record("geoip_table", { "ip": .source.ip })
#     if geo_err == null {
#         if !is_nullish(geo.city_name) { .source.geo.city_name = string(geo.city_name) ?? "" }
#         if !is_nullish(geo.country_code) { .source.geo.country_iso_code = string(geo.country_code) ?? "" }
#         if !is_nullish(geo.country_name) { .source.geo.country_name = string(geo.country_name) ?? "" }
#         if !is_nullish(geo.region_name) { .source.geo.region_name = string(geo.region_name) ?? "" }
#         if !is_nullish(geo.timezone) { .source.geo.timezone = string(geo.timezone) ?? "" }
#         if !is_nullish(geo.latitude) && !is_nullish(geo.longitude) {
#             .source.geo.location.lat = to_float(geo.latitude) ?? 0.0
#             .source.geo.location.lon = to_float(geo.longitude) ?? 0.0
#         }
#     }
# }
```

Do **not** do this after sanitizer:

```vrl
source_ip = to_string(.source.ip) ?? ""
```

Why: path-type narrowing can make `to_string(.source.ip)` infallible → `?? ""` triggers E651.

## ⚠️ `del()` Inside Type Guard (concern #162, 2026-05-30)

**Problem**: Inside `if is_object(.x) { ... }` / `if is_array(.x) { ... }`, strict Vector 0.36.0 narrows `.x` to its checked type. `del(.x)` then returns the narrowed type (not "any"). Wrapping with `object!()` / `array!()` becomes abort-on-infallible → **E620**.

```vrl
# ❌ WRONG — on Vector 0.36.0 strict:
# .event narrowed to object inside guard → del(.event) returns object →
# object!() abort-on-infallible → E620
if is_object(.event) && !is_null(get!(., ["event"])) {
    _ev = object!(del(.event))
    ...
}

# ✅ CORRECT — drop the wrapper, trust the narrowed type
if is_object(.event) && !is_null(get!(., ["event"])) {
    _ev = del(.event)
    # _ev is usable as object for downstream path access (_ev.email, etc.)
    ...
}
```

**Refines concern #109**: #109 says "inside `is_array()`/`is_object()` guards, extraction via `array!()`/`object!()` is REQUIRED". That's true for **plain path-access extraction** (`_v = .x`), where Vector 0.54.0 doesn't narrow → `_v` stays "any" → calls like `length(_v)` fail E103 → you need `array!(.x)` to coerce. But for **`del()`-extraction** the dynamic flips:

| Extraction pattern | 0.36.0 strict (narrows path) | 0.54.0 lenient (no narrow) | Portable fix |
|---|---|---|---|
| `_v = .x` (plain) | _v: object (narrowed) | _v: any | Use `_v = object!(.x)` (#109) |
| `_v = object!(.x)` | object!() infallible → E620 | object!() fallible → OK | Use `_v = object(.x) ?? {}` — but `??` may trigger E651 on 0.36 |
| `_v = del(.x)` | _v: object (narrowed; del() preserves) | _v: any (but usable for path access) | ✅ Just `_v = del(.x)` — works both |
| `_v = object!(del(.x))` | abort-on-infallible → E620 | OK | ❌ Drop the wrapper |

**Rule of thumb**: inside type guard,
- plain path → wrap with `array!()`/`object!()` (concern #109)
- `del()` path → NO wrapper (concern #162)

**Why `del()` doesn't need the wrapper on 0.54.0**: even though `_v = del(.x)` gives `_v` type "any" on lenient version, subsequent `_v.email` / `_v[0]` path-access operations work on `any` type — VRL allows path access on `any` and returns `any`. So no E103, no need to coerce.

**Applied**: 2026-05-30 — zoom-json.vrl v1.6.

---

## ⚠️ `to_string!()` Runtime Crash on Array Value (concern #167, 2026-05-30)

**Problem**: `to_string!(obj.field)` crashes at runtime when vendor sends `field` as **array**, not a scalar. Error: `unable to coerce [string, string] into string`. The event is **dropped entirely** by Vector — not soft-failed, not routed to centralized `failed-parse`. Silently lost.

```vrl
# ❌ WRONG — crashes when vendor sends authMethods as ["MFA", "Password"]
if exists(_vals.authMethods) { .auth_methods = to_string!(_vals.authMethods) }

# ✅ CORRECT — guard by type, comma-join for array, pass-through for string
if exists(_vals.authMethods) {
    _am = _vals.authMethods
    if is_array(_am) { .auth_methods = join(array!(_am), ", ") ?? "" } else if is_string(_am) { .auth_methods = string!(_am) }
}
```

⚠️ **VRL syntax gotcha**: `} else if {` MUST be on the same line. Multi-line:
```vrl
if is_array(_am) { ... }
else if is_string(_am) { ... }    # ❌ E203 syntax error
```

Use single-line:
```vrl
if is_array(_am) { ... } else if is_string(_am) { ... }    # ✅ OK
```

**High-risk field name patterns** (likely array):
- HTTP headers that can repeat: `User-Agent`, `X-Forwarded-For`, `Cookie`, `Accept-*`
- Plural-noun lists: `authMethods`, `failedAuthMethods`, `successAuthMethods`, `tags`, `categories`, `ruleMessages`, `ruleIds`
- Vendor-specific multi-value fields: check vendor docs for array vs scalar

**Low-risk** (almost always scalar):
- IDs (uid, gid, session_id, request_id)
- Timestamps
- Single-value categorical fields (severity, action, status)
- Names (user_name, hostname)
- Fields from `parse_cef` extension (CEF spec: extension values are always strings)
- Fields from `parse_regex` captures (always strings)
- Fields from `split()` result indexing (always strings)

**Variants of the fix pattern**:

```vrl
# Variant A: take first element of array (e.g. User-Agent — usually 1 anyway)
if is_array(_v) {
    _arr = array!(_v)
    if length(_arr) > 0 { .target = string(_arr[0]) ?? "" }
}

# Variant B: comma-join all elements (e.g. authMethods — preserve all)
if is_array(_v) { .target = join(array!(_v), ", ") ?? "" }

# Variant C: keep as array (e.g. ruleMessages — preserve structure)
if is_array(_v) { .target = array!(_v) }
```

Choose A/B/C based on downstream consumer (Kibana keyword search → B; ECS array-typed field like `process.args` → C; truncate for display → A).

**Distinct from concern #109**: #109 is about **compile-time** type narrowing causing E620 (the abort instruction is statically infallible). #167 is about **runtime** value type causing crash (the value at runtime is actually an array). Both look similar but #109 is caught by `vector vrl` compile, #167 only surfaces in production when vendor sends an array.

**Audit command**:
```bash
grep -rn 'to_string!(_[a-z_]*\.[A-Za-z]' vrl-parsers --include='*-json.vrl'
```
Review each match for whether the JSON field could be an array based on vendor docs / field name semantics.

**Applied**: 2026-05-30 — akamai-json.vrl v1.6 (User-Agent array crash from production logs); omnissa-json.vrl v1.5 (authMethods/failedAuthMethods/successAuthMethods, defensive fix).

---

## ⚠️ Index Template `index_patterns` Must Cover All `index_name` Values (concern #166, 2026-05-30)

**Problem**: Elasticsearch only applies an index template to indices whose name matches one of its `index_patterns` globs. If your parser writes `.index_name = "vendor"` (flat — concern #125 syslog soft fallback) but the template only declares `"index_patterns": ["vendor-*"]` (with dash), the template **never applies**. ES falls back to dynamic mapping → wrong field types → silent data corruption or `mapper_parsing_exception` cascading failures.

```json
"index_patterns": ["vendor-*"]      // ❌ doesn't match flat "vendor"
"index_patterns": ["vendor*"]       // ✅ flat + all suffixed routes
```

**Canonical pattern** for any parser — keep it short, 2 entries:
```json
"index_patterns": ["{vendor}*"]
```

Where `{vendor}` = the parser directory name (e.g. `sangfor-iag`, not `sangfor`). Covers flat route, typed/grouped routes, and `{vendor}-other` (concerns #44, #125, #136). Shared `index-template-failed-parse*.json` alone covers `failed-parse*`.

**Over-match caveat**: use the FULL parser name as prefix. `"cisco*"` would swallow `cisco-ftd`/`cisco-ios`/`cisco-meraki`/`cisco-wlc` — separate parsers, separate templates. `"cisco-meraki*"` is correct. Shared prefixes in this repo (aws, cisco, f5, gcp, google, huawei, microsoft, sangfor, sophos, trendmicro) are safe only because no bare-parent parser exists; if one is added, that template needs explicit `["{vendor}", "{vendor}-*"]` instead.

**Symptom**: ES sink log shows `mapper_parsing_exception` on dynamically-mapped fields (typically `url.full`, `event.created`, `observer.ip`) with `Not retriable; dropping the request`. Means template wasn't applied → ES guessed types from first doc → later docs conflict.

**Why over-broad globs are wrong**: `["cisco*"]` matches `cisco`, `cisco-meraki`, `cisco-ios`, `cisco-wlc` — different parsers/datasets that should NOT share a template. Use the full parser directory name; where a full prefix still overlaps another parser, use explicit flat name + dash-prefix glob.

**Migration after fix**: existing indices created before the template fix still have wrong dynamic mappings. Options:
- Delete the index → next event creates fresh with correct mapping (loses history)
- Reindex into a new index with correct mapping (preserves history)
- Wait for daily rollover (if using time-based indexes)

**Applied**: 2026-05-30 — mass-fix 72 parser templates via `/tmp/fix-templates.py` script.

**Audit command**:
```bash
for f in vrl-parsers/*/index-template-*.json; do
  parser=$(dirname "$f" | xargs basename)
  echo "=== $parser ==="
  grep "index_patterns" "$f"
  grep -h 'index_name\s*=' vrl-parsers/$parser/*.vrl | sort -u
done
```
Each `index_name` literal must be covered by at least one pattern.

---

## ⚠️ `to_int!(length(...))` → E620 — `length()` SELALU infallible integer

`length()` **selalu** mengembalikan integer dan **tidak pernah fail**. Membungkus dengan `to_int!()` (atau `to_int() ?? 0`) = abort/coalesce pada nilai yang sudah pasti integer → **E620** (`to_int!`) atau **E651** (`to_int() ??`).

```vrl
# ❌ WRONG — E620: length() sudah integer, to_int!() abort infallible
.behavior_count = to_int!(length(_beh))

# ❌ WRONG — E103: .threatgraph_indicators is type `any`, length() can't verify it's array
.indicator_count = length(.threatgraph_indicators)   # even inside is_array() guard — guard doesn't narrow

# ✅ CORRECT — extract array first, then length() (concern #109 REVISED)
if exists(.behaviors) && is_array(.behaviors) {
    _beh = array!(.behaviors)
    .behavior_count = length(_beh)
}
if exists(.threatgraph_indicators) && is_array(.threatgraph_indicators) {
    .indicator_count = length(array!(.threatgraph_indicators))
}
```

> Berlaku juga untuk fungsi lain yang return type sudah pasti: `to_int!()`/`to_string!()` di atas hasil aritmatika/`length()`/field yang baru di-assign = E620/E651.

---

## ⚠️ `parse_timestamp()` hanya 2 argumen → E106

`parse_timestamp(value, format)` hanya menerima **2 argumen**. Tidak ada parameter timezone.
Menambahkan argumen ke-3 (e.g. `"UTC"`) memicu **E106: wrong number of function arguments**.

```vrl
# ❌ WRONG — E106: too many arguments
_ts, _err = parse_timestamp(string!(.rt), "%b %d %Y %H:%M:%S", "UTC")

# ✅ CORRECT — hanya value + format
_ts, _err = parse_timestamp(string!(.rt), "%b %d %Y %H:%M:%S")
```

**Timezone handling:**
- ⚠️ `parse_timestamp` tanpa timezone info = pakai **system timezone** (BUKAN UTC!) — lihat concern #58
- Jika log ada offset (`+07:00`, `+0000`) → masukkan `%z` ke format string
- ⚠️ Jika log ada literal `Z` (ISO 8601 UTC) → **JANGAN** pakai literal `Z` di format! Pakai `replace("Z", "+0000")` + `%z` (concern #67)
- Contoh ISO 8601 yang BENAR:
```vrl
_ts_str = replace(string!(.field), "Z", "+0000")
_ts, _err = parse_timestamp(_ts_str, "%Y-%m-%dT%H:%M:%S%.f%z")
```

---

## ⚠️ Fallible expression sebagai function argument → E630

VRL **TIDAK** mengizinkan passing **fallible expression** (tanpa `!`) sebagai argument ke function lain.

**Key distinction**:
- `string!()`, `to_string!()`, `int!()`, `to_int!()` → **abort-on-error = infallible** → **BOLEH di-nest** ✅
- `to_string()`, `to_int()`, `parse_timestamp()` → **returns Result = fallible** → **TIDAK BOLEH di-nest** → E630 ❌

```vrl
# ✅ OK for RAW input fields — string!() infallible (abort unwrap)
original_msg = string!(.message)       # .message = raw input, type "any"
.subtype = downcase(string!(.cat))      # .cat = raw input before merge

# ❌ WRONG — E630: to_string() (tanpa !) adalah fallible, ga bisa di-nest
.subtype = downcase(to_string(.event.action))

# ✅ CORRECT for POST-MERGE fields — concern #129 pattern (works on 0.36.0 + 0.54.0)
.subtype = downcase(string(.event.action) ?? "")   # ?? makes it infallible → nestable

# ✅ CORRECT — extract fallible call ke variable dulu (alternative)
_val, _err = to_string(.event.action)
if _err == null { .subtype = downcase(_val) }
```

**Rule**: Functions **tanpa `!`** (`to_string`, `to_int`, `parse_timestamp`, dll) menghasilkan fallible expression — HARUS di-extract ke variable atau pakai `?? default` sebelum di-pass sebagai argument.
Functions **dengan `!`** (`string!`, `to_string!`, `int!`, `to_int!`) menghasilkan infallible expression — aman di-nest, **TAPI** hanya untuk raw/untyped fields (concern #129: post-merge fields trigger E620 on strict Vector).

---

## ⚠️ `translate_custom_fields: true` — NEVER `del()` translated names (concern #131)

`parse_cef(translate_custom_fields: true)` renames `cs1` → label value (e.g. `.policy_name`). After merge, these translated names **ARE the vendor data**. Deleting them = data loss.

```vrl
# After parse_cef(translate_custom_fields: true) + merge:
# cs1Label=policy_name cs1=/Common/vs → .policy_name = "/Common/vs"
# cs4Label=attack_type cs4=N/A → .attack_type = "N/A"

# ✅ OK — del standard CEF abbreviations (sudah ECS-mapped)
del(.src); del(.dst); del(.act); del(.spt); del(.dpt); del(.rt); del(.name)

# ❌ WRONG — deletes actual vendor data!
del(.policy_name)     # ← HILANG! ini cs1 value
del(.geo_location)    # ← HILANG! ini cs6 value
del(.attack_type)     # ← HILANG! ini cs4 value

# ✅ CORRECT — keep translated fields as-is at root
# policy_name, http_class_name, geo_location, attack_type, full_request → STAY

# ℹ️ del(.cs1)/del(.cs1Label) = NO-OP when translate: true (already renamed)
# del(.c6a1)/del(.c6a1Label) = OK (raw c6a removed, translated names stay)
```

**Coexistence**: Translated fields CAN coexist with ECS mappings:
- `.policy_name` stays at root (F5-specific search)
- `.rule.ruleset = .policy_name` (ECS cross-vendor search)
- Both are useful for different analyst workflows

---

## ⚠️ `translate_custom_fields: true` gagal pada duplicate csN labels

Beberapa vendor (terutama **Check Point**) mengirim **duplicate csN fields** dalam satu CEF message:
```
cs4Label=Protection Name cs4=Infecting_URL cs4Label=Threat Prevention Rule ID cs4={329CC625}
flexString2Label=Malware Action flexString2=DNS query flexString2Label=Attack Information flexString2=Reputation
```

`parse_cef(..., translate_custom_fields: true)` → **error**. Dan `parse_cef` dengan `false` hanya simpan **last value** (duplicate pertama hilang).

**VRL regex TIDAK support lookahead** (`(?=...)` → E101). Jadi gunakan **replace+split** approach:

```vrl
# --- STEP 1: Pre-extract ALL csN/flexN pairs SEBELUM parse_cef ---
_pre_custom = {}
_pipes = split(_cef_msg, "|", limit: 8)
if length(_pipes) >= 8 {
    _ext = string!(_pipes[7])
    # Insert newline at each key= boundary, then split into segments
    _delimited = replace(_ext, r'\s+(\w+)=', "\n$1=")
    _segments = split(_delimited, "\n")
    _cf_labels = {}
    for_each(_segments) -> |_i, _seg| {
        _seg_str = to_string(_seg)     # split() → [string] → tanpa ! (concern #132)
        if _seg_str != "" {
            _parts = split(_seg_str, "=", limit: 2)
            if length(_parts) == 2 {
                _k = string!(_parts[0])   # index access = fallible → ! needed
                _v = string!(_parts[1])   # index access = fallible → ! needed
                # Track custom field labels
                if match(_k, r'^(cs[1-6]|flexString[12]|flexNumber[12])Label$') {
                    _cf_labels = set!(_cf_labels, [_k], _v)
                } else if match(_k, r'^(cs[1-6]|flexString[12]|flexNumber[12])$') {
                    _lbl_key = _k + "Label"
                    _label, _lerr = get(_cf_labels, [_lbl_key])
                    if _lerr == null && !is_null(_label) {
                        _lbl_str = to_string!(_label)
                        _lk = replace(downcase(_lbl_str), " ", "_")
                        _pre_custom = set!(_pre_custom, [_lk], _v)
                    }
                }
            }
        }
    }
}

# --- STEP 2: parse_cef (last-wins for duplicates, tapi kita sudah punya semua) ---
parsed, err = parse_cef(_cef_msg, translate_custom_fields: false)
. = merge(., object(parsed))

# --- STEP 3: Merge pre-extracted pairs + cleanup ---
. = merge(., _pre_custom)
del(.cs1Label); del(.cs2Label); ... del(.cs1); del(.cs2); ...
```

Hasil: `protection_name`, `threat_prevention_rule_id`, `malware_action`, `attack_information` semua ada — tidak ada data hilang.

**Rule**: Default pakai `translate_custom_fields: true` (concern #42). TAPI jika vendor punya **duplicate csN** → pakai `false` + pre-extract replace+split approach di atas.

---

## ⚠️ CEF epoch milliseconds → integer division = float

VRL integer division (`/`) menghasilkan **float**, bukan integer. `from_unix_timestamp!()` REQUIRE integer.

```vrl
# ❌ WRONG — E110: from_unix_timestamp expects integer, got float
_rt_ms = to_int!(.rt)
.timestamp = from_unix_timestamp!(_rt_ms / 1000, unit: "seconds")

# ✅ CORRECT — explicit to_int! setelah division
_rt_ms = to_int!(.rt)
_rt_secs_f = _rt_ms / 1000
_rt_secs = to_int!(_rt_secs_f)
.timestamp = from_unix_timestamp!(_rt_secs, unit: "seconds")
```

**Rule**: Setelah division (`/`), SELALU `to_int!()` hasilnya sebelum pass ke function yang expect integer.

---

## ⚠️ Office hours: pakai event timestamp, bukan `@timestamp`

`."@timestamp"` di-set ke `now()` (waktu parsing/ingest). Untuk office hours detection, pakai `.timestamp` (event time dari log).

```vrl
# ❌ WRONG — waktu parsing, bukan waktu event
_ts_oh = ."@timestamp"

# ✅ CORRECT — waktu event dari log (parsed dari rt/time field)
_ts_oh = .timestamp
_dow = to_int!(format_timestamp!(_ts_oh, format: "%u", timezone: "Asia/Jakarta"))
_hour = to_int!(format_timestamp!(_ts_oh, format: "%H", timezone: "Asia/Jakarta"))
```

---

## ⚠️ VRL regex: NO lookahead / lookbehind (E101)

VRL menggunakan Rust `regex` crate yang **TIDAK** support:
- Lookahead: `(?=...)`, `(?!...)`
- Lookbehind: `(?<=...)`, `(?<!...)`

```vrl
# ❌ E101 — lookahead not supported
_all_kv = parse_regex_all(_ext, r'(?P<key>\w+)=(?P<val>.*?)(?=\s+\w+=|$)')

# ✅ Workaround: replace+split approach
_delimited = replace(_ext, r'\s+(\w+)=', "\n$1=")
_segments = split(_delimited, "\n")
# lalu iterate _segments, split masing-masing by "=" limit 2
```

**Rule**: Jangan pakai lookahead/lookbehind di VRL regex. Gunakan `replace` + `split` sebagai pengganti.

---

## ⚠️ `get()` fallible jika argument type unverified (E103)

`get(obj, [key])` menjadi **fallible** jika VRL tidak bisa verify type dari `obj` pada compile time. Sering terjadi pada object yang di-build dinamis (e.g. `_cf_labels = set!(_cf_labels, ...)` di dalam `for_each`).

```vrl
# ❌ E103 — infallible assignment, but get() is fallible here
_label = get(_cf_labels, [_lbl_key])

# ✅ Error-handling form
_label, _lerr = get(_cf_labels, [_lbl_key])
if _lerr == null && !is_null(_label) { ... }

# ✅ Abort form (jika yakin key pasti ada)
_label = get!(_cf_labels, [_lbl_key])
```

**Rule**: Jika `get()` error E103, gunakan `_val, _err = get(...)` atau `get!()`.

---

## 🎯 Smart Severity Routing (concern #54 + #87 + #91 revised)

**Rule**: Preserve raw vendor severity. Numeric → `event.severity` (integer). Text → `event.severity_class` (keyword direct), then normalize aliases/casing. Numeric `event.severity_class` requires a verified official format/vendor scale; no proof means omit the class. Spec lookup = allowed exception to #87; custom conversion stays forbidden.

### Pattern (Basic — without spec lookup)

```vrl
if exists(.severity) {
    _sev_int, _sev_err = to_int(.severity)
    if _sev_err == null {
        .event.severity = _sev_int           # numeric direct copy; raw .severity retained
    } else {
        .event.severity_class = string(.severity) ?? ""  # text direct copy; normalize later
    }
}
```

### Why Smart Routing

| Vendor format | Routes to | Index template type | Result |
|---------------|-----------|---------------------|--------|
| `severity=4` (int) | `event.severity` | `integer` | ✅ OK |
| `severity="3"` (numeric string) | `event.severity` (coerced) | `integer` | ✅ OK |
| `severity="warning"` (text) | `event.severity_class` → `Warning` | `keyword` | ✅ OK |
| `severity="High"` (text) | `event.severity_class` → `High` | `keyword` | ✅ OK |

**Benefits**:
- **No drops** — type always matches index template
- **No bias** — unverified numeric scales never get a class inference
- **Pure data fidelity** — raw vendor field stays alongside direct ECS copy
- **Analyst-friendly** — numeric vendors get integer sort/aggregate; text vendors get direct keyword query

### Pattern (With Official Spec Lookup — concern #91)

When the log format has an **official severity classification spec** (CEF, Syslog RFC 5424, CVSS), lookup is ALLOWED:

```vrl
# CEF severity (ArcSight official spec)
if exists(.severity) {
    _sev_int, _sev_err = to_int(.severity)
    if _sev_err == null {
        .event.severity = _sev_int
        # CEF spec class lookup (official ArcSight CEF format specification)
        if _sev_int <= 3 { .event.severity_class = "Low"
        } else if _sev_int <= 6 { .event.severity_class = "Medium"
        } else if _sev_int <= 8 { .event.severity_class = "High"
        } else { .event.severity_class = "Very High" }
        del(.severity)
    } else {
        .event.severity_class = string(.severity) ?? ""  # concern #129
        del(.severity)
    }
}

# Syslog RFC 5424 severity (official spec — 8 DISTINCT levels, DO NOT COLLAPSE)
# 0=Emergency, 1=Alert, 2=Critical, 3=Error, 4=Warning, 5=Notice, 6=Informational, 7=Debug
if exists(.severity) {
    _sev_int, _sev_err = to_int(.severity)
    if _sev_err == null {
        .event.severity = _sev_int
        # RFC 5424 per-level mapping (per https://www.rfc-editor.org/rfc/rfc5424)
        if _sev_int == 0 { .event.severity_class = "Emergency"
        } else if _sev_int == 1 { .event.severity_class = "Alert"
        } else if _sev_int == 2 { .event.severity_class = "Critical"
        } else if _sev_int == 3 { .event.severity_class = "Error"
        } else if _sev_int == 4 { .event.severity_class = "Warning"
        } else if _sev_int == 5 { .event.severity_class = "Notice"
        } else if _sev_int == 6 { .event.severity_class = "Informational"
        } else if _sev_int == 7 { .event.severity_class = "Debug" }
    }
}

# ⚠️ COMMON MISTAKE — DO NOT collapse RFC 5424 levels:
# ❌ WRONG: if _sev <= 1 { "Critical" }  # loses Emergency + Alert distinction
# ❌ WRONG: if _sev <= 3 { "Critical" }  # conflates Emergency/Alert/Critical/Error
# RFC 5424 defines 8 SEMANTIC levels that security teams rely on. Keep all 8.

# CVSS severity (NVD official spec)
# 0=None, 0.1-3.9=Low, 4.0-6.9=Medium, 7.0-8.9=High, 9.0-10.0=Critical
```

**Key**: Lookup must come from a **verified official format/framework or vendor specification**, NOT custom interpretation. Document the source URL and exact scale in `FIELD-MAPPING.md`. A placeholder URL, incomplete/conflicting scale, or search-result snippet is not proof. **DO NOT collapse levels** — each spec-defined level has distinct semantic meaning.

### Canonical `event.severity_class` labels

Use these output labels only when value is known or spec-defined:

| Family | Labels |
|--------|--------|
| Syslog RFC 5424 | `Emergency`, `Alert`, `Critical`, `Error`, `Warning`, `Notice`, `Informational`, `Debug` |
| Generic risk | `Low`, `Medium`, `High`, `Very High`, `Verbose` |
| CVSS only | `None` only for official CVSS score `0` |

Mandatory final normalizer after all assignments to `event.severity_class`:

```vrl
# --- Normalize event.severity_class casing ---
if exists(.event.severity_class) && is_string(.event.severity_class) {
    _severity_class_raw = strip_whitespace(string!(.event.severity_class))
    _severity_class_key = downcase(replace(replace(replace(_severity_class_raw, "_", "-"), " ", "-"), ".", "-"))

    if _severity_class_key == "info" || _severity_class_key == "informational" || _severity_class_key == "information" {
        .event.severity_class = "Informational"
    } else if _severity_class_key == "warn" || _severity_class_key == "warning" {
        .event.severity_class = "Warning"
    } else if _severity_class_key == "low" {
        .event.severity_class = "Low"
    } else if _severity_class_key == "medium" || _severity_class_key == "med" {
        .event.severity_class = "Medium"
    } else if _severity_class_key == "high" {
        .event.severity_class = "High"
    } else if _severity_class_key == "very-high" || _severity_class_key == "veryhigh" {
        .event.severity_class = "Very High"
    } else if _severity_class_key == "crit" || _severity_class_key == "critical" {
        .event.severity_class = "Critical"
    } else if _severity_class_key == "err" || _severity_class_key == "error" {
        .event.severity_class = "Error"
    } else if _severity_class_key == "emerg" || _severity_class_key == "emergency" {
        .event.severity_class = "Emergency"
    } else if _severity_class_key == "alert" {
        .event.severity_class = "Alert"
    } else if _severity_class_key == "notice" {
        .event.severity_class = "Notice"
    } else if _severity_class_key == "debug" {
        .event.severity_class = "Debug"
    } else if _severity_class_key == "verbose" {
        .event.severity_class = "Verbose"
    } else if _severity_class_key == "none" {
        .event.severity_class = "None"
    }
}
```

Normalizer scope: casing/known-alias cleanup only. Unknown labels stay unchanged. Never infer a severity class from a numeric vendor scale unless concern #91 allows an official spec lookup.

### Forbidden Conversions (concern #87)

```vrl
# ❌ FORBIDDEN — custom scale without official spec reference
if _sev >= 7 { .event.severity_class = "High" }       # what spec defines 7=High?
if _sev == 4 { .event.severity_class = "Medium" }     # PAN-OS-specific, not universal

# ❌ FORBIDDEN — text → numeric (reverse scale)
if .severity == "warning" { .event.severity = 4 }
if .severity == "critical" { .event.severity = 9 }   # arbitrary mapping

# ✅ ALLOWED — official CEF spec (concern #91)
if _sev_int <= 3 { .event.severity_class = "Low" }    # ArcSight CEF spec defines this
if _sev_int <= 6 { .event.severity_class = "Medium" } # ArcSight CEF spec defines this
```

### Index Template Setup

```json
{
  "event": {
    "properties": {
      "severity": { "type": "long" },
      "severity_class": { "type": "keyword" }
    }
  }
}
```

Map `event.severity` when numeric output exists. Map `event.severity_class` only when the parser emits a direct text class or verified numeric-scale class; an unverified numeric vendor emits `event.severity` only.

### Vendor Examples

| Vendor | Severity format | Output field |
|--------|-----------------|--------------|
| PAN-OS CEF | `severity=4` | `event.severity = 4` |
| FortiGate KV | `severity="warning"` | `event.severity_class = "warning"` |
| Sophos KV | `severity="high"` | `event.severity_class = "high"` |
| Check Point CEF | `severity="Critical"` | `event.severity_class = "Critical"` |
| AWS GuardDuty JSON | `severity: 8.5` (float) | `event.severity = 8` (to_int truncates) |
| Azure JSON | `severity: "High"` | `event.severity_class = "High"` |

---

<details>
<summary>Old severity_class mapping (HISTORICAL — DEPRECATED via concern #87 no-conversion rule)</summary>

`event.severity_class` disimpan sebagai **text class** untuk readability di dashboard.
`event.severity` tetap menyimpan **numeric value** dari raw log (CEF severity, syslog PRI, dll).

| Text Class | CEF Numeric | Syslog Numeric | Vendor Variants |
|---|---|---|---|
| `"Critical"` | 9-10 | 0-1 (Emergency/Alert) | `"very-high"`, `"critical"` |
| `"High"` | 7-8 | 2-3 (Critical/Error) | `"high"` |
| `"Medium"` | 4-6 | 4-5 (Warning/Notice) | `"medium"` |
| `"Low"` | 1-3 | 6 (Informational) | `"low"` |
| `"Informational"` | 0 | 7 (Debug) | `"unknown"`, `"informational"`, `"info"` |

```vrl
# CEF numeric → text class
_sev_str = string(.severity) ?? "0"    # concern #129: post-merge field
_sev_num = to_int!(_sev_str)
if _sev_num >= 9 { .event.severity_class = "Critical"
} else if _sev_num >= 7 { .event.severity_class = "High"
} else if _sev_num >= 4 { .event.severity_class = "Medium"
} else if _sev_num >= 1 { .event.severity_class = "Low"
} else { .event.severity_class = "Informational" }

# Syslog numeric → text class
if _sev <= 1 { .event.severity_class = "Critical"
} else if _sev <= 3 { .event.severity_class = "High"
} else if _sev <= 5 { .event.severity_class = "Medium"
} else if _sev == 6 { .event.severity_class = "Low"
} else { .event.severity_class = "Informational" }

# Check Point text → normalized text class
_sl = downcase(string(.severity) ?? "")   # concern #129: post-merge field
if _sl == "critical" || _sl == "very-high" { .event.severity_class = "Critical"
} else if _sl == "high" { .event.severity_class = "High"
} else if _sl == "medium" { .event.severity_class = "Medium"
} else if _sl == "low" { .event.severity_class = "Low"
} else { .event.severity_class = "Informational" }
```

**Rule**: ~~`event.severity_class` SELALU text class. `event.severity` tetap numeric dari raw log. Normalize semua variasi vendor (numeric, text, vendor-specific) ke 5 standard classes.~~ ⚠️ DEPRECATED — NO conversion (concern #87). Pakai Smart Severity Routing di atas.

</details>

---

## ⚠️ ISO 8601 Z Literal Gotcha (concern #67)

`parse_timestamp(val, "%Y-%m-%dT%H:%M:%SZ")` treats `Z` as a **literal character**, NOT as a UTC timezone indicator. VRL applies the **system timezone** instead → timestamp 7 hours off on UTC+7 systems!

This affects ALL JSON API sources with ISO 8601 UTC timestamps: AWS (CloudTrail, GuardDuty), Azure, SentinelOne, CrowdStrike, etc.

```vrl
# ❌ WRONG — literal Z, system timezone applied (7h off on UTC+7!)
_ts, _err = parse_timestamp(string!(.createdAt), "%Y-%m-%dT%H:%M:%S%.fZ")

# ✅ CORRECT — replace Z with +0000, use %z for proper UTC parsing
_ts_str = replace(string!(.createdAt), "Z", "+0000")
_ts, _err = parse_timestamp(_ts_str, "%Y-%m-%dT%H:%M:%S%.f%z")
```

**Pattern for multiple timestamps:**
```vrl
# Apply to EVERY timestamp field that ends with Z
if exists(.detail.createdAt) && .detail.createdAt != null {
    _ca_str = replace(string!(.detail.createdAt), "Z", "+0000")
    _ca_ts, _ca_err = parse_timestamp(_ca_str, "%Y-%m-%dT%H:%M:%S%.f%z")
    if _ca_err == null { .event.created = _ca_ts }
}
```

**Rule**: NEVER use literal `Z` in `parse_timestamp` format string. ALWAYS `replace("Z", "+0000")` + `%z`.

---

## ⏰ Timestamp Timezone Assessment (concern #58, REVISED 2026-05-26)

**Problem**: Log timestamps come in various formats with different timezone semantics. Incorrect handling causes double-offset bugs in Kibana (e.g., WIB timestamp stored as UTC → Kibana adds +7 → shows +14h).

### Timezone Assessment Checklist (MANDATORY before generating parser)

| Timestamp Format | TZ Info | Example | Handling |
|---|---|---|---|
| RFC 3164 (BSD syslog) | ❌ NONE — AMBIGUOUS | `May 26 16:02:21` | ASK user: device sends WIB or UTC? If WIB → append explicit `+0700` to the raw timestamp and parse with `%z`; do not subtract epoch offsets |
| ISO 8601 **tanpa** Z/offset (naive) | ❌ NONE — AMBIGUOUS | `2026-06-20 14:00:00` / `2026-06-20T14:00:00` | Struktur-log equivalent of RFC 3164. ASK user. If WIB → append `+0700` BEFORE parse |
| RFC 5424 | ✅ Explicit | `2026-05-26T15:55:01+07:00` | `parse_syslog()` handles correctly |
| ISO 8601 + Z | ✅ Explicit UTC | `2026-05-26T08:55:01Z` | Concern #67: replace Z → +0000 |
| Epoch (unix) | ✅ Always UTC | `1716724501` | `from_unix_timestamp()` — safe |

### ⚠️ Storage vs Display — dua layer timezone yang BEDA (jangan ketuker)

Mental model wajib sebelum mutusin handling timestamp:

| Layer | Apa | Timezone | Tugas siapa |
|---|---|---|---|
| **Storage** (ES `date` field) | nilai tersimpan | **SELALU UTC** | parser — normalisasi tz SUMBER ke UTC saat parse |
| **Display** (Kibana `dateFormat:tz`) | tampilan di UI | `Asia/Jakarta` | Kibana — convert otomatis dari UTC tersimpan |
| **Business logic** (`office_hours_status`) | field hasil hitung | **fixed `Asia/Jakarta`** | parser — hardcode, dihitung dari timestamp UTC-bener |

**Fakta penting:**
1. `dateFormat:tz` convert **SEMUA field bertipe `date`** (bukan cuma `@timestamp`) dan **berasumsi nilai tersimpan = UTC**.
2. **Display layer NGGAK BISA nyelametin storage yang salah.** Setting `dateFormat:tz` global = satu nilai buat semua index. Kalau ada index simpen WIB-as-if-UTC dan index lain UTC-bener, tz display yang sama bikin salah satunya meleset 7 jam. → **Mixed-source tz WAJIB diberesin di parser, bukan di Kibana.**
3. **JANGAN convert timestamp tersimpan ke WIB di parser by default** — nanti dobel-convert sama Kibana (`+14h` bug). Storage UTC, display yang urus WIB.
4. **Documented wall-clock exception**: kalau downstream baca ES date literal sebagai operational event time dan user/product explicit butuh wall-clock sumber, parser boleh simpan event-time sebagai wall-clock-as-UTC (`10:41:00+07:00` → `10:41:00Z`). Scope: `.timestamp`, `.syslog_timestamp`, `.event.created`; NEVER `@timestamp`.
5. **Business-logic field** (office hours, dll) = beda kasus: dia field hasil hitung, WAJIB fixed `Asia/Jakarta`, dihitung SETELAH timestamp dinormalisasi ke UTC atau memakai wall-clock exception yang documented. Angkat jadi named constant (`_BIZ_TZ`/`_BIZ_START`/`_BIZ_END`), bukan magic number.

### Pattern: naive ISO-8601 known-WIB (tempel `+0700`)

```vrl
# log ini sumbernya WIB tanpa offset → tempel +0700 biar storage tetap UTC-bener
_raw = string(.event_time) ?? ""
_ts, _e = parse_timestamp(_raw + "+0700", "%Y-%m-%d %H:%M:%S%z")   # atau %Y-%m-%dT... sesuai sumber
if _e == null { .timestamp = _ts }   # tersimpan UTC, Kibana display balik ke WIB ✅
```

### Rules

1. **`@timestamp` = ALWAYS `now()`** — ingest/processing time. NEVER overwrite from event timestamp.
2. **RFC 3164 + device WIB**: extract the raw timestamp string, append the assessed/device offset (`+0700`), then parse with `%z`. Never subtract epoch seconds from a timezone-less `parse_syslog()` result; that result depends on server/container timezone.
3. **RFC 5424 / epoch / ISO+Z**: timezone already explicit — no conversion needed by default. Exception: documented wall-clock operational mode may rewrite explicit source offset to `+0000` / `+00:00` before parse.
4. **Document timezone assumption/mode** di FIELD-MAPPING.md (e.g., "Timestamps are WIB — device is on-prem Indonesia" or "OpenShift relay stores wall-clock-as-UTC by product requirement").

### Heuristics for ambiguous formats (RFC 3164)

- **On-prem Indonesia** → biasanya WIB (UTC+7)
- **Cloud/SaaS** (AWS, Azure, GCP) → biasanya UTC
- **Network appliances** → check NTP config, usually local time
- **When in doubt** → ASK user, don't assume

### Pattern: RFC 3164 bare timestamp — extract raw string + explicit tz (✅ PORTABLE, anti server-tz)

Do not use epoch subtraction on `_parsed.timestamp`. `parse_syslog()` interprets a bare RFC3164 timestamp in the server timezone; subtracting a fixed offset therefore produces different results on UTC and local-time hosts.

Jangan andelin `parse_syslog` untuk bare-timestamp. **Ekstrak string mentah dari `original_msg` via
`parse_regex`, append offset numerik eksplisit (`+0700`) + parse pakai `%z`** (Vector 0.54.0).
⚠️ `parse_timestamp()` cuma terima 2 arg (value, format) — TIDAK ada arg timezone; lewat arg ke-3 =
error E106 "too many function arguments", config gagal compile (bug 2026-06-25). Hasil deterministik di
server manapun (verifikasi: `TZ=UTC vector vrl ...` harus == hasil lokal). RFC3164 tanpa tahun → append
tahun `now()`.

```vrl
# device kirim WIB tanpa offset. Ekstrak "Mar 16 21:38:21" mentah → append +0700 + %z → UTC bener.
_hm, _hme = parse_regex(original_msg, r'^<\d+>(?P<ts>[A-Z][a-z]{2}\s+\d+\s+\d{2}:\d{2}:\d{2})')
if _hme == null {
    _hy = format_timestamp!(now(), "%Y")
    _hwib, _he = parse_timestamp(string!(_hm.ts) + " " + _hy + " +0700", "%b %e %H:%M:%S %Y %z")
    # koreksi SEMUA field event-time biar konsisten (jangan cuma .timestamp)
    if _he == null { .timestamp = _hwib; .syslog_timestamp = _hwib; .event.created = _hwib }
}
# ⚠️ pakai %e (space/non-padded day) buat RFC3164 — single-digit day di-pad spasi ("Mar  6").
# ⚠️ JANGAN ada baris `.timestamp = .syslog_timestamp` UNGUARDED setelah ini (nimpa koreksi).
#    Section 8 fallback HARUS: if !exists(.timestamp) && exists(.syslog_timestamp) { ... }
```

### Pattern: RFC 3164 + device tz field (PREFERRED — portable)

If the log includes a timezone field (e.g. FortiGate `tz=+0700`), append it to the timestamp string and use `%z` in the format. **Works on ANY server timezone** — no hardcoded offset needed.

```vrl
# ✅ BEST — append tz field to format string, portable across UTC/WIB/any server
_current_year = format_timestamp!(now(), "%Y")
_tz_for_parse = string(.tz) ?? "+0000"
_ts_with_tz = _ts_str + " " + _current_year + " " + _tz_for_parse
_ts, _err = parse_timestamp(_ts_with_tz, "%b %d %H:%M:%S %Y %z")

# ❌ WRONG — parse bare timestamp first, then subtract fixed epoch offset.
# The initial interpretation depends on the host/container timezone.
_epoch_s = to_unix_timestamp(timestamp!(_raw_ts), unit: "seconds")
.syslog_timestamp = from_unix_timestamp!(_epoch_s - 25200, unit: "seconds")
```

**When to use**: Any device that sends both RFC 3164 header AND a timezone field in the body (FortiGate, Check Point, etc.)

### Pattern: Epoch eventtime as authoritative timestamp

If device provides epoch timestamp (e.g. FortiGate `eventtime` in nanoseconds), use it as authoritative and **guard** downstream parsers from overwriting.

```vrl
# Set flag BEFORE the if block so it's visible everywhere
_eventtime_ok = false

# Inside ECS mappings:
if !is_nullish(.eventtime) {
    _et_ns, _et_err = to_int(.eventtime)
    if _et_err == null {
        _et_secs = to_int(_et_ns / 1000000000)
        _et_ts, _et_ts_err = from_unix_timestamp(_et_secs, unit: "seconds")
        if _et_ts_err == null {
            .event.created = _et_ts
            .timestamp = _et_ts
            _eventtime_ok = true
        }
    }
}

# Guard BSD parser from overwriting:
if _parsed_ts != null {
    .syslog_timestamp = _parsed_ts
    if !_eventtime_ok {
        .event.created = _parsed_ts
        .timestamp = .event.created
    }
}

# Guard final timestamp section:
if !_eventtime_ok && exists(.syslog_timestamp) {
    .timestamp = .syslog_timestamp
}
```

**Rule**: Epoch > BSD. Always guard downstream timestamp assignments with a flag.

### Pattern: Explicit-offset wall-clock operational exception

Use only when user/product requirement wants literal source wall-clock in event-time fields, not true UTC storage.

```vrl
_syslog_ts_raw = replace(string!(_parts[0]), "+07:00", "+00:00")
_syslog_ts, _syslog_ts_err = parse_timestamp(_syslog_ts_raw, "%Y-%m-%dT%H:%M:%S%:z")
if _syslog_ts_err == null {
    .syslog_timestamp = _syslog_ts
    .event.created = _syslog_ts
    .timestamp = _syslog_ts
}

."@timestamp" = now()
```

### Pattern: RFC 5424 / epoch / ISO (default no conversion)

```vrl
# Timezone already explicit — keep as-is by default
.syslog_timestamp = _parsed.timestamp

."@timestamp" = now()
if exists(.syslog_timestamp) && is_timestamp(.syslog_timestamp) { .timestamp = .syslog_timestamp }
```

### Anti-patterns (FORBIDDEN)

```vrl
# ❌ DON'T use nanosecond arithmetic — VRL doesn't support timestamp - integer (silent fail!)
_corrected = _parsed.timestamp - 25200000000000

# ❌ DON'T overwrite @timestamp from event time
."@timestamp" = .syslog_timestamp

# ❌ DON'T add timezone offset (makes it worse)
_adjusted = _parsed.timestamp + 25200000000000

# ❌ DON'T keep as-is for RFC 3164 WIB — Kibana will add +7 again
.syslog_timestamp = _parsed.timestamp  # only OK if device sends UTC
```

**Lesson learned** (proxmox-syslog.vrl portability correction):
1. RFC 3164 `May 26 16:02:21` has no timezone; `parse_syslog()` interpretation varies with host/container timezone.
2. Fixed epoch subtraction only appears correct when the initial parse happened under an assumed timezone.
3. Portable fix: extract the raw timestamp string, append the confirmed device offset (for example `+0700`), then parse with `%z`.

**Lesson learned** (fortigate-cef.vrl v3.9→v3.10):
1. Added `eventtime` (nanosec UTC epoch) parsing → correctly set `.timestamp` to `10:50:37Z`
2. BUT downstream BSD parser **overwrote** it with `17:50:37Z` (wrong — parsed without tz on UTC server)
3. Local test passed (macOS WIB → `parse_timestamp` treated `17:50:37` as WIB → correct UTC)
4. Production failed (Docker UTC container → `parse_timestamp` stored `17:50:37Z` as-is → +7h)
5. **Fix**: (a) Use `%z` with device tz field for portable BSD parsing, (b) Guard with `_eventtime_ok` flag so epoch always wins
6. **Meta-rule**: When adding authoritative timestamps, ALWAYS guard ALL downstream timestamp setters. Test on UTC system, not just local WIB macOS.

---

## 🔲 Null for Empty String Fields (Post-Compact Pattern — concern #59)

> **Hubungan dengan concern #68**: Concern #68 adalah **blanket cleanup** yang konversi semua empty string `""` → `null` lalu `compact()` menghapus mereka. Setelah #68 jalan, fields seperti `auth_method=""` akan **HILANG** dari output. Concern #59 ini opsional **re-add** untuk vendor-specific fields yang HARUS muncul di schema meskipun kosong (untuk dashboard query consistency).

**Kapan pakai concern #59?** Hanya kalau dashboard/query DOWNSTREAM membutuhkan field tertentu untuk SELALU exist. Default behavior (concern #68 saja) sudah benar untuk 90% kasus.

**Rule**: Vendor-specific **string** fields yang **memang ada di log format** tapi kadang kosong → re-set ke `null` **SETELAH** compact. Per-parser only — fields yang parser kenal (e.g., Palo Alto GlobalProtect's `portal`, `auth_method`). **JANGAN** blanket-null ECS fields (`rule.name`, `event.action`, dll.) — itu hanya muncul kalau di-map dari log.

- **String fields**: `null` when empty (re-add after compact)
- **Integer fields**: `0` or skip (NOT null — ES integer type rejects null in some configs)
- **IP fields**: skip if `0.0.0.0` (NOT null — ES ip type rejects null)
- **ECS fields** (`source.ip`, `event.*`, `user.*`, etc.): excluded — they have their own defaults

**Implementation**: Run AFTER concern #68's `map_values` + `compact()`. Use `.type` field (not `_dev_class` variable) because the post-compact block is outside the `if _parse_ok { ... }` scope.

```vrl
# --- 4c. POST-ECS CLEANUP ---

# Concern #68: blanket empty string → null (MANDATORY)
. = map_values(., recursive: true) -> |value| {
    if is_string(value) {
        _s = string!(value)
        if _s == "" { null } else { value }
    } else { value }
}
. = compact(., recursive: true)  # OPSIONAL — skip jika null fields harus preserve di output (concern #90)

# Concern #59 (OPTIONAL): re-add specific vendor fields that MUST persist
# Only needed if downstream dashboard requires the field to always exist
if exists(.type) && .type == "globalprotect" {
    if !exists(.event_id) { .event_id = null }
    if !exists(.description) { .description = null }
    if !exists(.auth_method) { .auth_method = null }
    if !exists(.tunnel_type) { .tunnel_type = null }
    # ... all other string fields
}
```

**Why `.type` not `_dev_class`**: VRL variables are block-scoped. `_dev_class` is defined inside `if _parse_ok { ... }`. The post-compact block is outside this scope → **E701: undefined variable**. `.type` is a root field that persists across scopes.

---

## ⚠️ Variables Assigned Only Inside `if`/`else` Branches → E701 (concern #158, 2026-05-29)

**Problem**: VRL block-scopes variables strictly. A variable assigned **only inside** `if`/`else` branches is **NOT visible** in the enclosing scope after the block — even if both branches assign it. This differs from Go/Rust/Python where the merged binding is hoisted.

```vrl
# ❌ WRONG — E701: _msg undefined outside the if/else block
_data_m, _data_err = parse_regex(_event_data, r'...')
if _data_err == null {
    _msg = strip_whitespace(string!(_data_m.msg))
} else {
    _msg = _event_data
}
.message = _msg   # E701: call to undefined variable, did you mean "_ts"?

# ✅ CORRECT — pre-declare at outer scope, conditionally update
_data_m, _data_err = parse_regex(_event_data, r'...')
_msg = _event_data                                    # default in outer scope
if _data_err == null {
    _msg = strip_whitespace(string!(_data_m.msg))     # conditional override
}
.message = _msg   # ✅ _msg lives in outer scope, always defined
```

**Rule**: any local variable used **after** an `if`/`else`/`if-else if-else` block **MUST be pre-declared** in the enclosing scope with a sensible default. Treat in-branch assignments as overrides, not declarations.

**Common trigger patterns**:
- `_msg`, `_value` populated from `parse_regex()` success vs fallback
- `_type` derived from multiple branch conditions
- `_extracted` from try-fallback parsing chains
- Refactoring: when collapsing 2 branches into if/else, the previously top-level `_var = default` line gets removed → all branches set it → E701 outside

**Distinction from concern #102/#107 scoping**: that note covered "var defined in `if _parse_ok` used outside the parse_ok block". This concern (#158) covers the more subtle "var assigned in EVERY branch but still undefined outside" — applies even when all branches definitively assign.

**Verification**: this is a compile-time error, caught by `vector vrl --program ... 2>&1`. Local `./test-vrl.sh` may suppress stderr (see verification note in concern #109 REVISED) — always run `vector vrl` directly when debugging.

---

## 🔤 `downcase()` Hanya untuk Field Names, Bukan Values (concern #64)

**Rule**: `downcase()` hanya boleh dipakai untuk:
1. **Field name/key normalization** — snake_case loop (`downcase` pada KEY)
2. **Internal temp variable** untuk matching/routing — BUKAN di-output ke OpenSearch

**JANGAN** `downcase()` pada field VALUES yang di-output. Value WAJIB preserve original case dari raw log.

```vrl
# ❌ WRONG — downcase pada value, kehilangan original case
.subtype = downcase(string!(.cat))       # "spyware" (padahal di log juga "spyware", tapi kalau "Spyware" → hilang)
.threat_name = downcase(_dev_class_raw)  # "suspicious dns query ..." — case asli hilang!

# ✅ CORRECT — value langsung dari log, tanpa downcase
.subtype = string!(.cat)                 # preserve original: "spyware", "from-policy", dll
.threat_name = _dev_class_raw            # "Suspicious DNS Query (generic:foo)(123)"

# ✅ downcase HANYA di internal variable untuk comparison
_dev_class_raw = string!(.deviceEventClassId)   # original case: "Suspicious DNS Query ..."
_dev_class = downcase(_dev_class_raw)           # internal only: "suspicious dns query ..."
if _dev_class == "traffic" { ... }              # matching pakai _dev_class (lowercase)
.index_name = "vendor-" + _log_type             # routing pakai _log_type (lowercase)

# ✅ downcase di temp variable untuk routing/filtering
_gp_status = downcase(string!(.PanOSEventStatus))  # internal only
if _gp_status == "success" { _is_login_success = true }  # internal flag, NOT event.outcome (concern #87)
```

**NO EXCEPTION** (per concern #87 pure data fidelity): bahkan `network.transport` JANGAN di-downcase. Vendor kirim `proto=TCP` → output `network.transport = "TCP"`. ECS RFC convention lowercase = formatting opinion, bukan vendor truth. Analyst yang butuh case-insensitive query pakai `match` lowercase di Kibana.

```vrl
# ❌ FORBIDDEN (lama, deprecated by concern #87)
.network.transport = downcase(string!(.proto))

# ✅ CORRECT (raw case preserved)
.network.transport = string!(.proto)   # vendor "TCP" → output "TCP"
```

**Applies to semua parser**: CEF `deviceEventClassId`, `name`, `cat`, `act`, `proto`, syslog fields, dan field lain.

---

## 📊 Vendor-Specific Severity Scale (concern #65)

Not all vendors use the standard CEF 0-10 severity scale. Always check vendor documentation.

**PAN-OS** uses 0-5:

| PAN-OS Severity | Meaning | Standard CEF 0-10 equivalent |
|-----------------|---------|------------------------------|
| 0 | Informational | 0 |
| 1 | Informational | 1 |
| 2 | Low | 2-3 |
| 3 | Medium | 4-6 |
| 4 | High | 7-8 |
| 5 | Critical | 9-10 |

```vrl
# ❌ WRONG — generic CEF 0-10 mapping, PAN-OS severity 3 → "Low"
if _v >= 4 { "Medium" } else if _v >= 1 { "Low" }  # all DEPRECATED via concern #87
```

> ⚠️ **DEPRECATED** (concern #87): JANGAN map severity scale ke text class lagi. Keep raw `.severity` numeric. Per-vendor scale interpretation dilakukan analyst refer ke vendor docs.

---

## Traffic-only `event.original` retention exception (concern #66)

Default: keep `event.original` for success + failure. Traffic-only parsers MAY delete it after complete parsing when storage reduction is explicitly approved and reduced replay/forensics capability is documented.

**JANGAN implement tanpa approval eksplisit:**

```vrl
# traffic-only storage exception; run after all required extraction succeeds
if .type == "traffic" { del(.event.original) }
```

**Legacy candidates only** (firewall traffic — high volume):
- Palo Alto: `_log_type == "traffic"`
- FortiGate: `.type == "traffic"`
- FortiAnalyzer: `.type == "traffic"`
- FortiWeb: `.type == "traffic"`
- Check Point: `index_name == "checkpoint-traffic"`
- Sophos: `.type == "traffic"` (jika ada)

**JANGAN hapus** (perlu raw log untuk investigasi / low volume):
- Threat/UTM/IPS logs — perlu raw log untuk forensik
- System/Config/Event logs — low volume, penting untuk audit
- EDR (CrowdStrike, SentinelOne, Kaspersky) — low volume, alert-based
- API-based (Defender, SOCRadar, ThreatMon) — low volume
- GlobalProtect/VPN logs — low volume, perlu untuk auth audit

---

## 🔧 PAN-OS Direct CEF Quirks

PAN-OS direct syslog CEF differs from Cortex Data Lake CEF in 3 ways that break `parse_cef()`:

### 1. Space after CEF colon
PAN-OS sends `CEF: 0|...` (space after colon). `parse_cef` expects `CEF:0|...`.

```vrl
_cef_body = replace(string!(parts[1]), r'^\s+', "")
```

### 2. Six header fields (no Name)
Standard CEF: `Version|Vendor|Product|DevVer|ClassID|Name|Severity|Extensions` (7 fields).
PAN-OS direct: `Version|Vendor|Product|DevVer|ClassID|Severity|Extensions` (6 fields — no Name).

```vrl
if err != null {
    _hdr_pipes = split(_cef_body, "|", limit: 8)
    if length(_hdr_pipes) == 7 {
        # Inject empty Name field (duplicate ClassID as placeholder)
        _fixed = string!(_hdr_pipes[0]) + "|" + ... + "|" + string!(_hdr_pipes[4]) + "|" + string!(_hdr_pipes[5]) + "|" + string!(_hdr_pipes[6])
        parsed, err = parse_cef("CEF:" + _fixed, translate_custom_fields: true)
    }
}
```

### 3. Trailing empty key= extensions (REVISED by concern #89)
PAN-OS sends `PanOSGateway=` (empty value at end of string). This breaks `parse_cef`.

```vrl
# ❌ OLD (strip — field lost entirely)
_cef_body = replace(_cef_body, r'(\s+\w+=)+$', "")

# ✅ NEW (quote — field preserved as empty string → map_values converts to null)
_cef_body = replace(_cef_body, r'(\w+)=\s*$', "${1}=\"\"")
```

**Why quote not strip**: Stripping removes the field completely — `map_values` empty→null can't operate on a non-existent field. Quoting preserves the field as `""`, which `map_values` then converts to `null`, keeping the field in schema.

### Timestamp formats
| Source | PAN-OS Direct | Cortex Data Lake |
|--------|---------------|-----------------|
| `rt` | `%Y/%m/%d %H:%M:%S` | `%b %d %Y %H:%M:%S` |
| HRT | `%Y-%m-%dT%H:%M:%S%.f%:z` | same |

---

## ⚠️ del() Order: Copy BEFORE Allowed Delete (Raw Preservation)

**Problem**: `del(.RawField)` on vendor raw fields removes analyst-searchable vendor data. If it runs BEFORE an auto-capture loop or type-specific mapping block → field value is lost silently. No error, no warning — the data just disappears.

**Typical danger pattern**:
```
# Step 1: Type-specific block (e.g. GLOBALPROTECT)
if _dev_class == "globalprotect" {
    # maps some fields, but NOT PanOSActionFlags
}

# Step 2: General cleanup — KILLS the field
del(.PanOSActionFlags)   # ← data gone!

# Step 3: Auto-capture loop — too late
for_each(keys(.)) -> |_i, _k| {
    # PanOSActionFlags no longer exists here
}
```

**Fix**: Copy vendor raw to ECS/output and KEEP the vendor raw field:
```vrl
# ECS enrichment = copy, not move
if !is_nullish(.PanOSActionFlags) { .action_flags = string!(.PanOSActionFlags) }
# keep .PanOSActionFlags unless it is temp/runtime/conflict cleanup
```

Allowed deletes after copy/preservation:
- runtime/Vector metadata: `.host`, `.message` (except syslog body), `.file`, `.agent`, `.input`, `@metadata`
- syslog internals: `.facility`, `.version`, `.msgid`, `.structured_data`
- resolved CEF helper labels (`csLabel`, `cnLabel`, etc.) after proper fields exist
- temp/helper fields
- invalid typed-field cleanup
- true ECS path conflict after raw copied to safe flat field

**Audit checklist** for existing parsers:
1. Find all `del(.Field)` calls.
2. If `.Field` is vendor raw, default verdict = **remove delete**.
3. If delete is still needed, prove it is runtime/temp/helper/syslog-internal/resolved-label/invalid-typed-field/conflict cleanup.
4. For conflict cleanup, prove raw value is copied to a safe flat field before delete.

**Deprecated inline move pattern**:
```vrl
if exists(.src_ip) { .source.ip = del(.src_ip) }   # ❌ move; raw .src_ip lost
if exists(.src_ip) { .source.ip = .src_ip }        # ✅ copy; raw .src_ip kept
```

---

## JSON Parser: Flatten Nested Objects After Merge (concern #120)

**Problem**: `parse_json()` + `merge(., parsed, deep: true)` leaves nested objects (e.g. `deviceDetail`, `location`, `status`, `threatInfo`) in root. This is useful by default because vendor data remains parsed/searchable, but some parent objects can create OpenSearch mapping growth or conflicts if left unmanaged.

**Rules** (concern #120):
1. **Default: nested JSON is parsed and preserved first** — do not drop parent objects before extracting useful data.
2. **NEVER** use `encode_json()` to stringify whole nested objects/arrays — this creates unqueryable escaped JSON strings. Narrow exception: mixed-type leaf values inside preserved investigation arrays may be normalized to JSON string after helper fields are extracted (see mapping-safety note below).
3. **ALWAYS** extract needed fields explicitly to ECS or flat helper fields.
4. Add a clearly marked optional cleanup block with `#del(.parent)` lines commented by default. If the raw parent is not needed later, uncomment the `del()` line and remove stale parent mappings from the template.
5. Full raw data preserved in `event.original` — no data loss

**Preferred pattern (explicit extraction)**:
```vrl
# Flatten deviceDetail → device_* fields
if exists(.deviceDetail) && is_object(.deviceDetail) {
    _dev = object!(.deviceDetail)
    if exists(_dev.displayName) && !is_nullish(_dev.displayName) { .device_name = to_string!(_dev.displayName) }
    if exists(_dev.operatingSystem) && !is_nullish(_dev.operatingSystem) { .device_os = to_string!(_dev.operatingSystem) }
    if exists(_dev.deviceId) && !is_nullish(_dev.deviceId) { .device_id = to_string!(_dev.deviceId) }
}
# NESTED JSON PARENT CLEANUP — uncomment del() below if raw nested parent is not needed
# deviceDetail → device_*
#del(.deviceDetail)

# Flatten location → source.geo.* (ECS path)
if exists(.location) && is_object(.location) {
    _loc = object!(.location)
    if exists(_loc.city) && !is_nullish(_loc.city) { .source.geo.city_name = to_string!(_loc.city) }
    if exists(_loc.countryOrRegion) && !is_nullish(_loc.countryOrRegion) { .source.geo.country_iso_code = to_string!(_loc.countryOrRegion) }
    if exists(_loc.state) && !is_nullish(_loc.state) { .source.geo.region_name = to_string!(_loc.state) }
}
# NESTED JSON PARENT CLEANUP — uncomment del() below if raw nested parent is not needed
# location → source.geo.*
#del(.location)
```

**Generic auto-flatten (last resort for proven unknown/dynamic nested objects)**:

Do **not** add a root-wide catch-all flatten loop just because the parser is JSON. First prove the payload has real dynamic nested schemas that cannot be covered by explicit helpers. If the JSON is flat, or has one/two stable nested parents, use explicit extraction and remove the generic loop.

Decision gate:
- KEEP generic catch-all: SaaS/audit APIs with variable nested arrays/objects across event types (e.g. Microsoft 365 `DeviceProperties[]`, Defender `evidence[]`, Google Workspace `events[].parameters[]`, GCP Audit `protoPayload`, GCP SCC `finding`, Google Alert Center `data`).
- REMOVE generic catch-all: flat wrappers/envelopes where nested fields are stable and already mapped (e.g. Kafka audit envelope, Cloudflare Logpush, simple Sophos Central events).
- LIMIT generic catch-all: if only one parent is variable, scope the loop to that parent instead of scanning every root key.
- Requirement: document why generic loop exists in `FIELD-MAPPING.md`; if parser >80ms and loop is dead/redundant, remove it.

```vrl
_ecs_ns = ["source", "destination", "event", "observer", "rule", "file", "process",
    "user", "threat", "host", "agent", "ecs", "dns", "http", "url", "tls",
    "network", "vulnerability", "organization", "container", "log", "group"]
_root_keys = keys(.)
for_each(_root_keys) -> |_i, _k| {
    _ks = to_string(_k)
    _val, _verr = get(., [_ks])
    if _verr == null && _val != null && is_object(_val) {
        _is_ecs = false
        for_each(_ecs_ns) -> |_j, _ns| {
            if _ks == to_string(_ns) { _is_ecs = true }
        }
        if !_is_ecs {
            _obj = object!(_val)
            _sub_keys = keys(_obj)
            for_each(_sub_keys) -> |_j, _sk| {
                _sks = to_string(_sk)
                _sv, _sv_err = get(_obj, [_sks])
                if _sv_err == null && _sv != null && !is_object(_sv) && !is_array(_sv) {
                    _snake = replace(_sks, r'([a-z])([A-Z])', "${1}_${2}")
                    _snake = replace(_snake, r'([A-Z]+)([A-Z][a-z])', "${1}_${2}")
                    _snake = downcase(_snake)
                    _snake = replace(_snake, r'[^a-z0-9]+', "_")
                    _snake = replace(_snake, r'^_|_$', "")
                    if _snake != "" && !exists(., [_snake]) {
                        . = set!(., [_snake], _sv)
                    }
                }
            }
            . = remove!(., [_ks])
        }
    }
}
```

> ✅ **Arrays are now handled** (2026-06-22, Improvement B rollout — 27 parsers). The enhanced catch-all (section 7z) handles three array patterns:
> 1. **Name/Value pairs** (`[{Name:"x", Value:"y"}]`) → flattened to `parent_x = "y"`
> 2. **Generic object arrays** (`[{a:1}, {a:2}]`) → per-key arrays `parent_a = [1, 2]`
> 3. **Scalar arrays** (`["a", "b"]`) → left as-is at root
>
> Sub-objects inside nested objects are still SKIPPED (not encode_json'd). They live in `event.original`. If you need specific sub-object data, extract it explicitly before the auto-flatten.
>
> See `improvement.md` § B-Template for the standard catch-all block. Reference implementation: `microsoft-365/microsoft-365-json.vrl`.

### Mapping-safety exception: mixed-type leaf values

Some investigation arrays use `{field,type,value}` objects where `value` can be string, number, or array. Example:

```json
[
  { "field": "processCmd", "type": "command_line", "value": "powershell ..." },
  { "field": "processPid", "type": "process_id", "value": 33556 },
  { "field": "objectRawDataStr", "type": "amsi_rawDataStr", "value": ["Get-WmiObject ..."] }
]
```

If the raw array must be preserved for investigation:

1. Create flat helper fields first: `highlighted.processCmd`, `highlighted.processPid`, etc.
2. Normalize only the unstable leaf (`value`) to a stable string:
   - scalar → `to_string(...) ?? ""`
   - array/object → `encode_json(...)`
3. Add index template mapping for helper namespace (e.g. `highlighted.*` as `keyword`).

This is different from stringifying the whole nested object. The raw structure remains usable, and the query-friendly helper field preserves field/value correlation.

**FORBIDDEN anti-patterns**:
- ❌ `.field_json = encode_json(.nested_array)` — creates ugly escaped JSON in output
- ❌ Leaving `deviceDetail: {...}` or `location: {...}` in output — creates nested mappings
- ❌ Using `map_keys(recursive: true)` and assuming nested objects will "just work"

**When to use**:
- **Explicit extraction** (preferred): when log schema is KNOWN (Microsoft Entra, Defender, etc.)
- **Generic auto-flatten**: when schema is UNKNOWN/dynamic (SentinelOne, CrowdStrike) or many fields change between versions

---

## 🏗️ Section 2 Pattern: Adapter Layer for Format Evolution (concern #71)

**Architecture rule**: Parser dibagi 2 layer — **Section 2 (PARSE)** = vendor adapter (evolves), **Section 3-9** = standardized (stable). Format baru ditangani HANYA di Section 2. Section 3-9 jangan diubah karena breaking changes ke parser lain.

**Log type rule**: Different log types dari 1 device (e.g. threat, traffic, globalprotect dalam `paloalto-cef.vrl`) **share Section 3-9 identik**. Yang beda HANYA: (a) parsing quirks di Section 2, (b) `if _log_type ==` conditions di Section 3 untuk type-specific ECS field mapping, (c) index routing. Semua concerns berlaku **uniform** ke semua log types — JANGAN buat pattern khusus per log type.

### Mental Model

```
┌──────────────────────────────────────────────────────────────────┐
│  ADAPTER LAYER (vendor-specific, evolves per format variant)    │
│                                                                  │
│  Section 1: SAVE ORIGINAL                                        │
│  Section 2: PARSE ← format detection + fallback chain            │
│              ↓ (output: parsed object merged to root)            │
└──────────────────────────────────────────────────────────────────┘
                             ↓
┌──────────────────────────────────────────────────────────────────┐
│  STANDARDIZED LAYER (same across ALL parsers)                    │
│                                                                  │
│  Section 3: ECS MAPPINGS (vendor fields → ECS)                   │
│  Section 4: INDEX NAME + snake_case + empty→null                 │
│  Section 5: DEFAULTS                                             │
│  Section 6: BOOLEAN → STRING                                     │
│  Section 7: CLEANUP (.host, .message, .file)                     │
│  Section 8: TIMESTAMP                                            │
│  Section 9: OFFICE HOURS                                         │
└──────────────────────────────────────────────────────────────────┘
```

### File vs Section 2 Layer Decision Tree (concern #72)

**Pertanyaan**: log baru, harus bikin file baru atau cukup tambah layer di file existing?

```
Log baru masuk
    │
    ├─ Test ke parser existing (file yang format-nya match)
    │   ├─ PASS → Add FULL verbatim SAMPLES.md entry (concern #69); executable fixture may duplicate it, never replace it
    │   └─ FAIL → Continue
    │
    ├─ Format detection function-nya BEDA dari existing parser?
    │   (CEF butuh parse_cef, JSON butuh parse_json, KV butuh parse_key_value)
    │   ├─ YA → BIKIN FILE BARU: vrl-parsers/{vendor}/{vendor}-{format}.vrl
    │   │       (e.g. paloalto-csv.vrl terpisah dari paloalto-cef.vrl)
    │   └─ TIDAK → Continue (variant within same format)
    │
    ├─ Variant format same-type (e.g. CEF direct vs CEF Log Forwarder)?
    │   ├─ Header beda? → Section 2b layer
    │   ├─ Quirks empty values / escaping / separator? → Section 2c layer
    │   ├─ Vendor pakai schema alternatif? → Section 2e lenient fallback
    │   └─ Tambah ke Section 2 di file EXISTING (concern #71)
    │
    └─ Multi-format dari satu source (CEF DAN KV mixed)?
        ├─ Volume tinggi & jelas terpisah → Separate files
        │     (e.g. f5-asm-cef.vrl + f5-asm-kv.vrl)
        └─ Sometimes mixed di same stream → Single file dispatcher
              (e.g. f5-asm-cef+kv.vrl, fortigate-cef+kv.vrl, flowmon-cef+syslog.vrl)
```

**Rule of thumb**: "Satu `parse_*()` call cukup untuk handle semua varian?"
- ✅ YES → Same file, Section 2 layer
- ❌ NO → New file `{vendor}-{format}.vrl`

### File Naming Convention (concern #5)

```
vrl-parsers/{vendor}/
├── {vendor}-cef.vrl          # CEF format
├── {vendor}-json.vrl         # JSON API
├── {vendor}-kv.vrl           # Key-value (URL-encoded or space-delimited)
├── {vendor}-syslog.vrl       # Syslog (BSD or RFC 5424)
├── {vendor}-csv.vrl          # CSV-style structured (e.g. PAN-OS native)
├── {vendor}-cef+kv.vrl       # Multi-format dispatcher (CEF + KV)
├── {vendor}-cef+syslog.vrl   # Multi-format dispatcher (CEF + Syslog)
├── changelog.md              # Shared across all parsers in this folder
├── FIELD-MAPPING.md          # Shared field map
├── SAMPLES.md                # Shared samples (group by format)
└── index-template-{vendor}.json   # ONE per vendor (concern #45)
```

### Examples in Repo

| Vendor | Files | Why |
|--------|-------|-----|
| `paloalto` | `paloalto-cef.vrl` + `paloalto-csv.vrl` | Format-level split (parse_cef vs parse_csv) |
| `fortigate` | `fortigate-cef.vrl` + `fortigate-kv.vrl` + `fortigate-cef+kv.vrl` | Separate per format + hybrid dispatcher |
| `f5` | `f5-asm-cef.vrl` + `f5-asm-kv.vrl` + `f5-asm-cef+kv.vrl` | Same pattern as FortiGate |
| `crowdstrike` | `crowdstrike-json.vrl` only | Single API JSON format |
| `aruba` | `aruba-syslog.vrl` only | Single syslog format |
| `paloalto` (CEF only) | `paloalto-cef.vrl` v2.1 | CEF direct + CEF Log Forwarder via Section 2 fallback chain (no separate file) |

---

### Section 2 Sub-pattern (CEF example)

```vrl
# --- 2. PARSE CEF ---
_parse_ok = false
parts = split(original_msg, "CEF:", limit: 2)

# 2a: Format detection — set parse_error if not parseable
if !contains(original_msg, "CEF:") {
    .parse_error = "No CEF: marker in log"
    .index_name = "failed-parse"
}

# 2b: Header extraction — syslog wrapper timestamp + observer.ip
if !exists(.parse_error) {
    _header_raw = string!(parts[0])
    # Extract syslog timestamp from header
    # Extract source IP/hostname from header
    # Set .observer.ip / .observer.hostname / .timestamp
}

# 2c: Pre-processing — vendor quirks (concern #60, #70, #89)
if !exists(.parse_error) {
    _cef_body = replace(string!(parts[1]), r'^\s+', "")
    _cef_body = replace(_cef_body, r'(\w+)=\s*$', "${1}=\"\"")      # trailing empty → quote (concern #89)
    _cef_body = replace(_cef_body, r'(\w+)= (\w+=)', "$1=\"\" $2")   # mid-stream empty (3x pass)
    _cef_body = replace(_cef_body, r'(\w+)= (\w+=)', "$1=\"\" $2")
    _cef_body = replace(_cef_body, r'(\w+)= (\w+=)', "$1=\"\" $2")
    cef_portion = "CEF:" + _cef_body

    # 2d: Primary parse
    parsed, err = parse_cef(cef_portion, translate_custom_fields: true)

    # 2e: Lenient fallbacks — most-specific to most-lenient
    if err != null {
        # Fallback A: 6-header field inject (PAN-OS direct CEF, concern #60)
        _hdr_pipes = split(_cef_body, "|", limit: 8)
        if length(_hdr_pipes) == 7 {
            _fixed = ... inject empty Name field ...
            parsed, err = parse_cef("CEF:" + _fixed, translate_custom_fields: true)
        }
    }
    if err != null {
        # Fallback B: orphan csN — disable label translation (concern #70)
        parsed, err = parse_cef(cef_portion, translate_custom_fields: false)
    }

    # 2f: Result handling
    if err != null {
        .parse_error = "CEF parse failed: " + to_string(err)
        .index_name = "failed-parse"
    } else {
        _parse_ok = true
        . = merge(., object(parsed), deep: true)
        .event.original = original_msg  # restore in case merge clobbered
    }
}

# Section 3 onwards uses _parse_ok flag — STANDARDIZED, don't modify per-format
if _parse_ok { /* ECS mappings */ }
```

### When New Format Variant Arrives

**Workflow**:

1. **Test existing parser** — if PASS, just add to SAMPLES.md (concern #69, full log).
2. **If FAIL**, identify quirk category:
   - Missing/wrong header? → Section 2b
   - Special chars / empty values / different separators? → Section 2c
   - Different parse function? → Section 2d (or new branch in 2a/2d)
   - Vendor returns alternate schema? → Section 2e (lenient fallback)
3. **Add layer in Section 2** — additive, don't modify existing layers.
4. **Test BOTH old + new samples** — regression check.
5. **Section 3-9 stays untouched** unless new ECS field needs mapping (which is normal, not architectural change).
6. **Document**: SAMPLES.md (full log) + changelog.md (version bump) + workflow concern (if pattern is reusable across vendors).

### Anti-patterns to Avoid

| ❌ Anti-pattern | ✅ Better |
|----------------|-----------|
| New format = new parser file | Add format dispatch in Section 2 of existing parser |
| Modify Section 3 ECS mappings to handle format quirk | Pre-process in Section 2c, keep Section 3 vendor-agnostic |
| Skip parse error handling ("just abort") | Always set `parsed_status` + `parse_error`. Header fail → `failed-parse`. Body fail (header OK) → flat vendor index (concern #125) |
| Hardcode format-specific logic in Section 7-9 | Section 7-9 is universal — quirks belong in Section 2 |
| Replace existing parse logic | Add as fallback branch — keep old logic for backward compat |

### Benefits

- **Modular** — each format variant = separate Section 2 layer, no cross-impact
- **Testable** — Section 2 can be tested with sample inputs, Section 3-9 verified via fixtures
- **Graceful degradation** — fallback chain handles unknown variants without losing data
- **Audit signal** — `parsed_status="failure"` volume = leading indicator for new format (filter by `parse_error` field)
- **No breaking changes** — adding fallback never breaks existing samples
- **Standardization** — Section 3-9 patterns reusable across all vendors

### Cross-reference

- Concern #3: Failed parse handling (CEF/JSON/KV hard failure → `failed-parse` plus `parser_name`; syslog body failure → soft fallback)
- Concern #60: PAN-OS direct CEF quirks (Section 2c examples)
- Concern #70: CEF mid-stream empty values + orphan csN (Section 2c, 2e examples)
- Concern #34: Truncated CEF repair (Section 2c example)
- Concern #32: Fragment/split log handling (Section 2a/2c example)

---

## ⚠️ Restore `.event.original` After Merge (concern #73)

**Problem**: `merge(., parsed, deep: true)` replaces `.event.original` kalau `parsed` punya field bernama `event` (nested object dengan key `original` atau standalone `event` field). Common di vendor yang kirim CEF/JSON dengan `event=` atau JSON dengan `"event": "..."`.

**Symptom**: `.event.original` di output jadi `null`, atau ke-replace dengan vendor value (e.g. `"session-end"` instead of full raw log).

**Pattern (WAJIB di semua parser yang pakai merge)**:

```vrl
# Section 1: SAVE ORIGINAL
original_msg = string!(.message)
.event.original = original_msg

# Section 2f: After successful parse + merge, RESTORE
if err == null {
    _parse_ok = true
    . = merge(., object(parsed), deep: true)
    .event.original = original_msg   # ← WAJIB restore (merge bisa clobber)
}
```

**Why `original_msg` (local var) instead of re-reading `.message`?**: `.message` kemungkinan udah di-`del()` atau di-clobber. Local variable `original_msg` = stable reference dari awal Section 1.

**Anti-pattern**:
```vrl
# ❌ BAD - assume merge preserves event.original
. = merge(., parsed, deep: true)
# .event.original might be null/clobbered now!
```

**Affected parsers**: All CEF (paloalto, fortigate, checkpoint, etc.), all JSON dengan deep merge, KV parsers.

---

## ⚠️ Office Hours Null Guard (concern #74)

**Problem**: Section 4c `compact(., recursive: true)` (concern #68) menghapus `.timestamp` kalau value-nya `null` setelah empty-string-to-null conversion. Section 9 office hours pakai `format_timestamp!(.timestamp, ...)` → **abort** (function dengan `!`) → seluruh parser fail untuk event tersebut.

**Symptom**: Random events fail dengan error `"function call error for \"format_timestamp\" at (X:Y): expected timestamp, got null"` ATAU `"... got string"`. Happen kalau `.timestamp` null/missing post-compact, ATAU `.timestamp` masih string mentah (JSON parser yang merge event tanpa device event-time → string `timestamp` field lolos).

**Pattern (WAJIB di Section 9)**:

```vrl
# --- 9. OFFICE HOURS DETECTION ---
# Type guard: post-compact bisa hapus .timestamp; JSON parser bisa biarkan .timestamp string mentah.
# is_timestamp() jaga null + tipe-string sekaligus, fallback ke @timestamp (selalu ada dari Section 8).
_ts_oh = ."@timestamp"
if exists(.timestamp) && is_timestamp(.timestamp) {
    _ts_oh = .timestamp
}
_dow = to_int!(format_timestamp!(_ts_oh, format: "%u", timezone: "Asia/Jakarta"))
_hour = to_int!(format_timestamp!(_ts_oh, format: "%H", timezone: "Asia/Jakarta"))

if _dow >= 1 && _dow <= 5 && _hour >= 8 && _hour < 18 {
    .office_hours_status = "within"
} else {
    .office_hours_status = "outside"
}
```

**Why `is_timestamp(.timestamp)` (not just `exists()` atau `!= null`)?**: VRL `exists()` returns `true` jika key ada walau value `null`. `&& .timestamp != null` menutup kasus null tapi BUKAN kasus tipe-salah: JSON parser yang `merge()` event mentah bisa biarkan `.timestamp` berupa **string** (event tanpa device event-time, mis. snapshot status modul). String itu lolos `!= null` → `format_timestamp!()` abort `"expected timestamp, got string"`. `is_timestamp()` false untuk null DAN string, jadi satu guard ini menutup dua-duanya.

**Anti-pattern**:
```vrl
# ❌ BAD - exists() alone insufficient
if exists(.timestamp) { _ts_oh = .timestamp }   # bisa null!
_hour = to_int!(format_timestamp!(_ts_oh, ...))  # ABORT kalau null

# ❌ BAD - `!= null` lolos string mentah (JSON parser)
if exists(.timestamp) && .timestamp != null { _ts_oh = .timestamp }  # ABORT kalau string
```

**Reference**: Bug discovered in `paloalto-cef.vrl` v2.0 → fixed in v2.1. Pattern propagated ke `vrl-templates.md` Shared Sections.

---

## ⚠️ Multi-Pass Regex for Non-Overlapping Matches (concern #75)

**Problem**: VRL pakai Rust `regex` crate. `replace()` mencari **non-overlapping** matches — setelah satu match consumed, scanner lanjut dari posisi setelah match (bukan dari posisi setelah start match). Kalau pattern bisa overlap, satu pass cuma catch alternate.

**Example**: Replace `(\w+)= (\w+=)` (key= followed by another key=) dalam `KEY1= KEY2= KEY3= KEY4=`:

```
Pass 1:
  KEY1= KEY2= KEY3= KEY4=
  ^^^^^^^^^^^                   ← match 1: "KEY1= KEY2="
              ^^^^^^^^^^^       ← match 2: "KEY3= KEY4="
  Result: KEY1="" KEY2= KEY3="" KEY4=
                       ^^^^^^^  ← still has overlap!

Pass 2:
  KEY1="" KEY2= KEY3="" KEY4=
          ^^^^^^^^^^^^^         ← match: "KEY2= KEY3="
  Result: KEY1="" KEY2="" KEY3="" KEY4=
                                ^^^^^  ← KEY4 still trailing

Pass 3:
  KEY1="" KEY2="" KEY3="" KEY4=
                                ^^^^^^  ← match trailing key=
  Result: stable
```

**Pattern**:

```vrl
# Apply 3-5 passes until stable
_body = original_body
_body = replace(_body, r'(\w+)= (\w+=)', "$1=\"\" $2")  # pass 1
_body = replace(_body, r'(\w+)= (\w+=)', "$1=\"\" $2")  # pass 2
_body = replace(_body, r'(\w+)= (\w+=)', "$1=\"\" $2")  # pass 3
# Optional: pass 4-5 for very dense patterns
```

**How many passes?**:
- 2 passes: handles up to 4 consecutive empty values
- 3 passes: up to 8 (typical for PAN-OS Log Forwarder v2.0)
- 5 passes: up to 32 (overkill for production, but safe)

**Affected concerns**:
- #70: CEF mid-stream empty values
- #51: Check Point duplicate csN labels (pre-extraction)
- #34: Truncated CEF repair
- Custom regex-based normalization in any parser

**Alternative**: Pakai `for_each` loop dengan break condition. Tapi `replace()` 3x lebih simple + predictable.

---

## ⚠️ `is_nullish()` vs `!= null` — When to Use Which (concern #76)

| Function | Catches | Use Case |
|----------|---------|----------|
| `is_nullish(v)` | `null`, `""`, `" "`, `"-"` | Vendor data input, syslog placeholders, CEF/KV parsed values |
| `v != null` (strict) | Only `null` | Post-compact checks, internal pipeline state |
| `exists(.f)` | Key exists (any value, incl. null) | Initial detection sebelum mapping |

### When to Use `is_nullish()` (concern #36)

Vendor data sering pakai placeholder values untuk "empty":
- Cisco: `"-"`
- Sophos: `""`
- Syslog RFC 5424: `"-"` (NILVALUE)
- Some KV parsers: `" "` (single space)

```vrl
# ✅ GOOD - catches all vendor empty markers
if !is_nullish(.src_ip) {
    .source.ip = string!(.src_ip)
}
```

### When to Use `!= null` (Strict)

Setelah `compact(., recursive: true)` (concern #38), empty strings udah dibuang dari Section 4c (concern #68). Yang tersisa cuma `null` (rare) atau valid values. Strict check lebih cepat:

```vrl
# ✅ GOOD - post-compact strict check (field non-timestamp)
if exists(.some_field) && .some_field != null {
    _x = .some_field
}
# ⚠️ Untuk .timestamp yg masuk format_timestamp! pakai is_timestamp() (lihat "Office Hours Null Guard"):
# `!= null` lolos string mentah dari JSON parser → crash. is_timestamp() jaga null + string sekaligus.
if exists(.timestamp) && is_timestamp(.timestamp) {
    _ts_oh = .timestamp
}
```

### When to Use `exists()` Alone

Cuma cek presence, value bisa apa aja (incl. `null`):

```vrl
# ✅ GOOD - early detection sebelum strict null check
if exists(.field) {
    if !is_nullish(.field) {
        # process
    }
}
```

### Anti-patterns

```vrl
# ❌ BAD - is_nullish on already-compacted data (overkill, slower)
if !is_nullish(.timestamp) { ... }  # post-compact: cuma butuh != null

# ❌ BAD - != null on raw vendor data (misses "" and "-")
if .src_ip != null { ... }  # vendor "-" lolos, jadi observer.ip = "-"

# ❌ BAD - exists() alone for value check
if exists(.field) { .output = .field }  # value bisa null!
```

---

## ⚠️ CEF `cnNLabel` / `csNLabel` Order Matters (concern #78)

**Problem**: `parse_cef(translate_custom_fields: true)` REQUIRE specific order: `csNLabel=Foo cs1=Bar` (Label DULU, then value). Vendor seperti **Cortex Data Lake** dan beberapa SIEM-relay kirim **reversed**: `cs1=Bar csNLabel=Foo` → parse_cef gagal pair → output field jadi raw `cs1` (un-translated).

**Detection**: Output JSON masih punya `cs1`, `cs2`, dst sebagai field name (instead of label-translated). Ini sign label translation gagal.

**Fix Option A: Disable translation, manual translate post-parse**:

```vrl
parsed, err = parse_cef(cef_portion, translate_custom_fields: false)

if err == null {
    p = object!(parsed)

    # Manual pair extraction
    _custom = {}
    _i = 1
    while _i <= 10 {
        _key = "cs" + to_string(_i)
        _label_key = _key + "Label"
        _val, _ = get(p, [_key])
        _label, _ = get(p, [_label_key])
        if _label != null && _val != null {
            _label_str = downcase(replace(string!(_label), r'\W+', "_"))
            _custom = set!(_custom, [_label_str], _val)
        }
        _i = _i + 1
    }
    . = merge(., _custom, deep: true)
}
```

**Fix Option B: Pre-process to reorder pairs**:

```vrl
# Pre-process: move csNLabel before csN
_body = parts[1]
# Match "csN=value csNLabel=labelname" → swap to "csNLabel=labelname csN=value"
_body = replace(_body, r'(cs\d+)=(\S+)\s+(cs\d+Label)=(\S+)', "$3=$4 $1=$2")
# Apply 3x (multi-pass per concern #75)
_body = replace(_body, r'(cs\d+)=(\S+)\s+(cs\d+Label)=(\S+)', "$3=$4 $1=$2")
_body = replace(_body, r'(cs\d+)=(\S+)\s+(cs\d+Label)=(\S+)', "$3=$4 $1=$2")
```

**Recommendation**: Option A (manual translate) lebih reliable karena tidak depend pada regex matching value boundaries.

**Affected vendors**: Cortex Data Lake, some Splunk Heavy Forwarder relays, custom SIEM intermediaries yang restructure CEF.

**Cross-reference**:
- Concern #25: CEF custom fields context-dependent
- Concern #42: `translate_custom_fields: true` default
- Concern #51: Duplicate csN labels (Check Point)

---

## 🚫 Data Fidelity Rule (concern #87) ⭐ FUNDAMENTAL

**Core principle**: Parser TIDAK BOLEH generate field yang valuenya kita decide manual / static / interpretation. Output WAJIB pure dari raw vendor log.

### Allowed Field Sources

| Source | Example | Rationale |
|--------|---------|-----------|
| ✅ Raw vendor field | `.action` kept as-is | Preserve vendor raw |
| ✅ Direct ECS map | `.source.ip = .src` | One-to-one copy (no interpretation), raw kept |
| ✅ Operational derived | `.timestamp = parse_timestamp(.t, ...)`, `.office_hours_status = ...` | Required by infrastructure (not vendor interpretation) |
| ✅ Routing key | `.index_name = "vendor-" + .type`, `.event.dataset = "vendor.type"` | Pipeline routing (not analytical) |
| ✅ Data hygiene | snake_case keys (concern #43), empty→null (concern #68) | Structural normalization |
| ✅ Official spec lookup | `event.severity_class` via CEF/Syslog/CVSS spec (concern #91) | Format spec defines mapping, NOT parser writer |
| ✅ Semantic `.type` with raw `.subtype` | `.type = "vpn"` (from IKE module) + `.subtype = "ike"` | Raw preserved in subtype (concern #157). Mapping must be defensible & universally recognized |

### ❌ FORBIDDEN Fields (DELETED FOREVER)

| Field | Why Forbidden | What to do instead |
|-------|---------------|--------------------|
| `event.outcome` | BLACKLISTED — ECS only allows `success`/`failure`/`unknown`, vendor values never match exactly. Vendor status/result → flat field (`alert_status`, `incident_status`) |
| `event.severity_class` (manual) | Custom scale conversion tanpa official spec reference | Keep raw `.severity` numeric. ✅ EXCEPTION: official spec lookup (CEF/Syslog/CVSS) = ALLOWED (concern #91) |
| `event.category` | Manual ECS array `["network"]`, `["intrusion_detection"]` | Use root `.type` (raw vendor field) |
| `event.type` (ECS array) | Manual ECS taxonomy `["connection"]`, `["start"]`, `["end"]` | Use root `.type` (raw vendor field) |
| `event.kind` | Manual classification `alert`/`event`/`metric` | Skip — analyst infers from context |
| Custom static tags | `tags = ["firewall", "production"]` | Skip — analyst tags via Kibana |
| Hardcoded fallback | `.rule.name = "Unknown"` | Leave field absent if no raw source |
| Composite derived | `.event.action = .category + "_" + .verb` | Keep raw fields separate |

### Reasoning

> **Quote from user**: "kalau sample cuma kasih `severity=warning`, kita gak tau scale lengkapnya emergency/critical/etc — kalau kita decide sendiri = bias + misleading. Better keep raw, biar analyst refer ke vendor docs/internet untuk konteks."

Static decide = **bias injection**. Parser writer assumption ≠ vendor truth ≠ analyst expectation.

### Anti-pattern

```vrl
# ❌ FORBIDDEN — manual interpretation
if .action == "allow" { .event.outcome = "success" }
else if .action == "deny" { .event.outcome = "failure" }
else { .event.outcome = "unknown" }   # alert? drop? = ???

# ❌ FORBIDDEN — manual ECS taxonomy
.event.category = ["network"]
.event.type = ["connection"]
.event.kind = "event"

# ❌ FORBIDDEN — scale conversion TANPA official spec reference
if _sev >= 7 { .event.severity_class = "High" }   # what spec? custom = forbidden

# ✅ ALLOWED — official CEF spec lookup (concern #91)
# if _sev_int <= 3 { .event.severity_class = "Low" }   # ArcSight CEF spec
```

### Correct Pattern

```vrl
# ✅ Keep raw vendor fields as-is
# .action and .verdict stay queryable at root

# ✅ Smart severity routing (concern #54 + #91)
_sev_int, _sev_err = to_int(.severity)
if _sev_err == null {
    .event.severity = _sev_int                     # numeric direct copy
    # Official CEF spec lookup (concern #91)
    if _sev_int <= 3 { .event.severity_class = "Low"
    } else if _sev_int <= 6 { .event.severity_class = "Medium"
    } else if _sev_int <= 8 { .event.severity_class = "High"
    } else { .event.severity_class = "Very High" }
} else {
    .event.severity_class = string!(.severity)     # text direct copy, normalize known aliases later
}

# ✅ Direct ECS copy (no interpretation), raw fields kept
.source.ip = .src
.destination.ip = .dst
.user.name = .duser

# ✅ Routing keys (operational, not analytical)
.type = string!(.log_type)              # raw vendor field
.index_name = "vendor-" + .type         # derived routing
.event.dataset = "vendor." + .type      # ECS routing convention
```

---

## 🎯 Pre-Generation IP/Port Field Analysis (concern #88) ⭐ MANDATORY

**Step 4.5 di workflow** — sebelum generate parser, WAJIB audit mendalam SEMUA field di sample log untuk identify mana yang bisa map ke `source.ip`, `source.port`, `destination.ip`, `destination.port`.

### Why It Matters

Vendor sering pakai naming yang ambiguous:
- PAN-OS `PanOSPrivateIPv4` — internal IP user (= source dari user perspective)
- GlobalProtect `assigned_ip` — IP assigned ke client (= source kalau outbound, destination kalau viewing dari corp network)
- F5 `clientside.local_ip` — local F5 ASM IP (= source)
- FortiGate `srcip`/`dstip` — straightforward
- Custom syslog: free-text IP di MSG body (e.g. `User logged in from 192.168.1.1`)

Skip analysis → langsung pakai default `0.0.0.0` → field penting hilang dari output → analyst gak bisa investigate.

### Audit Checklist

Sebelum generate parser, scan sample log untuk SEMUA field name yang mengandung:

```
src*       → source.ip / source.port / source.address
dst*       → destination.ip / destination.port / destination.address
source*    → source.*
dest*      → destination.*
client*    → biasanya source (perspective: server received)
server*    → biasanya destination (perspective: client connecting)
local*     → biasanya source (perspective: device originating)
remote*    → biasanya destination (perspective: device originating)
addr*      → IP — but cek context (src or dst?)
ip*        → IP — but cek context
host*      → hostname or IP — needs validation
port*      → port — but cek context
```

### Audit Command

```bash
# Quick scan untuk IP/port-related fields di sample
grep -oE '"\w*(?:src|dst|source|dest|client|server|local|remote|addr|ip|port|host)\w*"\s*:\s*"[^"]+"' sample.json | head -30

# Untuk CEF/KV
grep -oE '\b\w*(?:src|dst|source|dest|client|server|local|remote|addr|ip|port|host)\w*=[^ ]+' sample.log | head -30
```

### Decision Process

1. **Identify field**: list semua candidate field
2. **Check context**: vendor docs untuk perspective (source vs destination)
3. **Validate format**: pastiin format IP (IPv4/IPv6) atau port (integer)
4. **Document mapping**: tulis di FIELD-MAPPING.md
5. **Implement**: di parser dengan `is_ipv4()` validation
6. **Fallback default**: hanya kalau bener-bener gak ada raw field

### Example: PAN-OS GlobalProtect

```
Sample fields:
- src=158.140.182.8                 ← public IP (raw)
- PanOSPrivateIPv4=10.1.127.52       ← assigned internal IP
- shost=                             ← empty
- dvchost=GPPT_1583966_ap-...        ← GP gateway hostname
```

**Analysis**:
- `src` = public IP user dari = `source.ip` (user is the source)
- `PanOSPrivateIPv4` = assigned internal IP = bisa jadi `source.address` (alternate IP)
- `dvchost` = GP gateway = `observer.hostname` (the one logging)
- Destination? GlobalProtect logs gak ada explicit destination field → set default `"0.0.0.0"` di defaults section

**Mapping**:
```vrl
.source.ip = .src                                    # public IP, raw kept
if exists(.PanOSPrivateIPv4) {
    .source.address = .PanOSPrivateIPv4              # internal IP (alternate), raw kept
}
# .destination.ip akan jadi "0.0.0.0" via defaults section
```

### Anti-pattern

```vrl
# ❌ BAD — skip analysis, langsung default
# Defaults section:
.source.ip = "0.0.0.0"        # padahal ada src=...!
.destination.ip = "0.0.0.0"

# Result: PanOSPrivateIPv4 hilang, src=158.140.182.8 hilang dari output
```

### Cross-reference

- ECS source/destination: ECS-STANDARD.md
- IP validation: `is_ipv4()` (concern #13)
- Default IP/port: workflow Output Requirements section

---

## ✅ Trailing Empty Key= → Quote, Not Strip (concern #89)

**Problem**: Trailing `key=` (empty value at end of CEF/KV string) — vendor sends field with no value. Old approach stripped them entirely with `replace(body, r'(\s+\w+=)+$', "")` — **field lost**, never appears in output.

**Fix**: Quote the empty value to `key=""` so `parse_cef`/`parse_key_value` can parse it as empty string → `map_values` converts to `null` → field preserved in schema.

```vrl
# ❌ OLD — strip (field gone forever)
_cef_body = replace(_cef_body, r'(\s+\w+=)+$', "")

# ✅ NEW — quote (field preserved as "" → null via map_values)
_cef_body = replace(_cef_body, r'(\w+)=\s*$', "${1}=\"\"")
```

**Flow**:
1. Raw: `PanOSGateway=` (trailing empty)
2. After quote: `PanOSGateway=""`
3. After `parse_cef`: `.PanOSGateway = ""`
4. After `map_values`: `.PanOSGateway = null`
5. After snake_case: `.gateway = null` (field preserved!)

**Applies to**: ALL formats with trailing empty keys (CEF, KV). Mid-stream empty values (concern #70) still use 3-pass quote pattern.

---

## ✅ Declarative Array+Loop for ECS Mappings (concern #92)

**Problem**: Verbose per-field if-blocks for ECS mapping — each field = 3 lines (if + assignment + del). 30 fields = 90 lines.

**Fix**: Declare `[raw_field, ecs_path]` pairs in array, loop once.

### String Mapping Pattern

```vrl
_str_map = [
    ["src", "source.ip"],
    ["dst", "destination.ip"],
    ["duser", "user.name"],
    ["act", "event.action"],
    ["cat", "category"],
    ["dvchost", "observer.hostname"],
]

for_each(_str_map) -> |_, m| {
    _ma = array!(m)
    _raw = to_string(_ma[0])
    _ecs_path = split(to_string(_ma[1]), ".")
    _val, _err = get(., [_raw])
    if _err == null && _val != null && !is_nullish(_val) {
        . = set!(., _ecs_path, _val)
    }
}
```

### Integer Mapping Pattern

```vrl
_int_map = [
    ["spt", "source.port"],
    ["dpt", "destination.port"],
    ["in", "source.bytes"],
    ["out", "destination.bytes"],
]

for_each(_int_map) -> |_, m| {
    _ma = array!(m)
    _raw = to_string(_ma[0])
    _ecs_path = split(to_string(_ma[1]), ".")
    _val, _err = get(., [_raw])
    if _err == null && _val != null {
        _int_val, _int_err = to_int(_val)
        if _int_err == null { . = set!(., _ecs_path, _int_val) }
    }
}
```

**Benefits**:
- Adding a field = 1 line in array (not 3 lines of if/set/del)
- Easy to audit: all mappings in one place
- Easy to extend: just append to array
- Loop body reusable across parsers (copy-paste array, same loop)

**Note**: Delete of raw fields can also use array+loop (concern #93).

---

## ✅ Dynamic Delete Array (concern #93)

**Problem**: ~70 `del()` calls scattered across parser. Hard to audit, easy to miss.

**Fix**: Centralize all keys to delete in one array, loop once.

```vrl
_to_delete = [
    "src", "dst", "spt", "dpt", "duser", "act", "cat",
    "dvchost", "in", "out", "proto", "severity",
    "deviceEventClassId", "name", "rt", "start",
]

for_each(_to_delete) -> |_, k| {
    _ks = to_string(k)
    _v, _ = get(., [_ks])
    if _v != null { . = remove!(., [_ks]) }
}
```

**Benefits**:
- All deleted keys visible in one array
- Adding/removing = 1 string in array
- `get()` check prevents error on missing keys (safe for multi-type logs where not all fields exist)

---

## ✅ `includes()` for Long OR Conditions (concern #95)

**Problem**: `if x == "a" || x == "b" || x == "c" || x == "d"` — verbose, hard to maintain.

**Fix**: `includes([array], value)` — clean, extensible.

```vrl
# ❌ LAMA — verbose
if _log_type == "threat" || _log_type == "traffic" || _log_type == "url" || _log_type == "data" {
    .index_name = "vendor-" + _log_type
}

# ✅ BARU — concise
if includes(["threat", "traffic", "url", "data"], _log_type) {
    .index_name = "vendor-" + _log_type
}

# ✅ Also works for subtype routing
if includes(["threat", "traffic"], _log_type) && !is_nullish(.cat) {
    .subtype = string!(.cat)
} else if _log_type == "globalprotect" && !is_nullish(.event.action) {
    .subtype = string!(.event.action)
} else {
    .subtype = _log_subtype
}
```

**Note**: `includes()` is infallible — no `!` needed. Works with string arrays, integer arrays, etc.

---

## ✅ Timestamp Fallback Loop (concern #96)

**Problem**: Multiple timestamp fields (e.g. `rt`, `start`) with multiple format possibilities — each needs separate parse block = duplicated code.

**Fix**: Nested loops — outer over `[field, target]` pairs, inner over format strings.

```vrl
_ts_fields = [["rt", "timestamp"], ["start", "event.start"]]
_ts_fmts = ["%Y/%m/%d %H:%M:%S", "%b %d %Y %H:%M:%S %z", "%b %d %Y %H:%M:%S"]

for_each(_ts_fields) -> |_, tf| {
    _tfa = array!(tf)
    _field = to_string(_tfa[0])
    _target = to_string(_tfa[1])
    _raw_val, _raw_err = get(., [_field])
    if _raw_err == null && _raw_val != null {
        _raw_str = to_string!(_raw_val)
        _ts_parsed = null
        for_each(_ts_fmts) -> |_, fmt| {
            if _ts_parsed == null {
                _fmt_str = to_string(fmt)
                _ts_try, _ts_try_err = parse_timestamp(_raw_str, _fmt_str)
                if _ts_try_err == null { _ts_parsed = _ts_try }
            }
        }
        if _ts_parsed != null {
            _target_path = split(_target, ".")
            . = set!(., _target_path, _ts_parsed)
        }
    }
}
```

**Benefits**:
- Adding new field = 1 pair in `_ts_fields`
- Adding new format = 1 string in `_ts_fmts`
- First successful format wins (guard `_ts_parsed == null`)
- No code duplication for similar timestamp parsing blocks

---

## Dead `null` No-Op Cleanup (concern #97)

After bulk refactoring that removes field assignments from if/else blocks (e.g. concern #87 removed `event.outcome`, `event.category`), VRL `null` is used as a no-op placeholder to keep blocks syntactically valid. These become **dead code** that must be cleaned up.

### Patterns to Remove

```vrl
# Pattern 1: entire if block is dead → DELETE block
if _action == "allowed" {
    null
}

# Pattern 2: else branch is dead → DELETE else
if _action == "blocked" {
    .event.action = "block"
} else {
    null
}

# Pattern 3: standalone null at end of block → DELETE line
    .type = "system"
    .subtype = "httpd"
    null                          # ← dead, remove
    .index_name = "vendor-system"
```

### Post-Refactor Checklist

```bash
# WAJIB run after any bulk refactor
grep -rn '^\s*null$' vrl-parsers/ --include="*.vrl"
# Zero matches = clean. Any match = review context and remove.
```

**Discovery**: 95 orphan `null` statements found across 12 parsers after #87 refactor.

---

## Office Hours Null-Safe Pattern (concern #98)

Extends concern #74. The inline ternary is NOT null-safe:

```vrl
# ❌ ANTI-PATTERN — will abort if .timestamp exists but is null
_ts_oh = if exists(.timestamp) { .timestamp } else { ."@timestamp" }
_dow = to_int!(format_timestamp!(_ts_oh, ...))   # ABORT if _ts_oh is null
```

```vrl
# ✅ SAFE PATTERN — type guard (null + string sekaligus)
_ts_oh = ."@timestamp"
if exists(.timestamp) && is_timestamp(.timestamp) { _ts_oh = .timestamp }
_dow = to_int!(format_timestamp!(_ts_oh, format: "%u", timezone: "Asia/Jakarta"))
_hour = to_int!(format_timestamp!(_ts_oh, format: "%H", timezone: "Asia/Jakarta"))
```

**Why**: `exists()` returns true even if value is null. Post-`compact()` (concern #68) can also leave `.timestamp` as null. The 2-line pattern guarantees `_ts_oh` is always a valid timestamp.

**Status**: All 36 parsers standardized to 2-line pattern (2026-05-01).

---

## File Consolidation Rule (concern #99)

**Rule**: One production `.vrl` file per vendor-format combination. Never keep pilot, reference, or versioned copies alongside production.

| Scenario | Action |
|----------|--------|
| Same format, different optimization level | Keep latest only, rename to `{vendor}-{format}.vrl` |
| Same format, different variant (e.g. CEF direct + LF) | Same file, Section 2 layer (#71) |
| Different format (CEF vs CSV vs JSON) | Separate files (#72) |
| Pilot/smart/reference implementation | Delete after patterns are applied to production file |

**Example** (2026-05-01):
- `paloalto-cef-smart.vrl` (v2.1) + `paloalto-cef-v3.vrl` + `paloalto-cef.vrl` → **1 file**: `paloalto-cef.vrl` (v3.0)
- `paloalto-csv.vrl` stays separate (different format)
- `sentinelone-json-v3.vrl` + `sentinelone-json.vrl` → **1 file**: `sentinelone-json.vrl`

---

## Index Template Must Update With Parser (concern #100)

When adding a new field to parsers, the corresponding index template(s) **MUST** be updated in the same session.

**Checklist** (per field addition):
1. ✅ Add field to parser code
2. ✅ Add field to `index-template-{vendor}.json` with correct type
3. ✅ Add changelog entry

**If forgotten**: Elasticsearch's dynamic template maps unmapped fields as `text` + `.keyword` sub-field. This causes:
- `keyword` fields (e.g. `office_hours_status`) become `text` → aggregation/filtering breaks
- `integer` fields become `text` → range queries break
- `date` fields become `text` → time-based queries break

**Batch pattern** (Python) — used 2026-05-01 to add `office_hours_status` to 29 templates:
```python
import re, glob
for f in glob.glob('vrl-parsers/*/index-template-*.json'):
    with open(f) as fh: content = fh.read()
    if 'office_hours_status' in content: continue
    lines = content.split('\n')
    new_lines = []
    inserted = False
    for line in lines:
        # Find closing brace of "properties" block (8 spaces + })
        if not inserted and re.match(r'^        \}', line):
            # Add trailing comma to previous property line if missing
            j = len(new_lines) - 1
            while j >= 0 and new_lines[j].strip() == '': j -= 1
            if j >= 0 and new_lines[j].rstrip().endswith('}'):
                new_lines[j] = new_lines[j].rstrip() + ','
            new_lines.append('            "office_hours_status":   { "type": "keyword" }')
            inserted = True
        new_lines.append(line)
    with open(f, 'w') as fh: fh.write('\n'.join(new_lines))
```

---

## Changelog Discipline (concern #101)

Changelogs **MUST** be updated in the same session as code changes.

**Required elements per version entry**:
```markdown
## v{X.Y} — {YYYY-MM-DD}

**{Summary line}.**
- **{Change title}** ({concern ref}): {description}
- **Compile verified**: all parsers pass `vector vrl -p`
```

**Anti-pattern**: "I'll update the changelog later" → documentation debt accumulates → future sessions have no context for what changed.

**Batch update** acceptable for cross-cutting changes (e.g. Phase 2 applied same patterns to all parsers).

---

## Syslog Pre-Generation Assessment (concern #102)

Syslog beda dari CEF/JSON/KV — body free-form atau structured varies per vendor. Assessment **WAJIB** dilakukan sebelum generate parser, karena strategi parsing-nya berbeda total.

### Step A — Header Format Detection

Ambil 3-5 sample log, cek leading bytes:

| Pattern | Format | Example |
|---------|--------|---------|
| `<PRI>1 ts host app pid msgid` | RFC 5424 | `<5>1 2026-04-27T15:21:28Z host CEF:0\|...` |
| `<PRI>Mon DD HH:MM:SS host` | RFC 3164 BSD | `<134>Apr 22 10:15:46 host sshd[1746]: ...` |
| `YYYY-MM-DDTHH:MM:SS+TZ ip host tag:` | ISO 8601 wrapper (no PRI) | `2026-05-01T01:31:28+00:00 172.16.4.181 host tag:` |
| `Mon DD HH:MM:SS host` | BSD without PRI | `Apr 22 10:15:46 host process: ...` |
| Custom | vendor-specific | manual regex |

### Step B — Body Structure Tier (CRITICAL!)

Setelah header strip, cek body 3-5 sample:

#### **Tier 1 — Structured KV/JSON/CEF inline**

Body punya **konsisten structure** across all events. Indicators:
- `[key:value] [key:value]` (bracket format)
- `key=value key=value` (KV format → `parse_key_value`)
- `{...}` (JSON inline → `parse_json`)
- `CEF:0|...` inline → `parse_cef` (file naming: `{vendor}-cef.vrl` not syslog!)

**Strategy**: parse body sekaligus pakai built-in parser atau split-by-pattern. **Tidak butuh regex per event type**.

```vrl
# Example: [k:v] format (Sequis BA)
_pairs = split(replace(_body, r'^\[|\]\s*$', ""), "] [")
_kv = {}
for_each(_pairs) -> |_, p| {
    _ps = to_string(p)
    _parts = split(_ps, ":", limit: 2)
    if length(_parts) == 2 {
        _kv = set!(_kv, [string!(_parts[0])], string!(_parts[1]))
    }
}
. = merge(., _kv, deep: true)
```

#### **Tier 2 — Free-form per Event Type**

Body **beda-beda per event type** dengan known patterns. Indicators:
- Prefix kata kerja: `"Delivery start..."`, `"Connection opened"`, `"ICID 123 close"`
- Multi-pattern per vendor (10-20 different message structures)

Contoh vendor: IronPort, sshd, named (BIND), Postfix, Cisco IOS.

**Strategy**: regex chain dengan `!exists(.rule.name)` guard, first match wins.

```vrl
# Pattern 1
_m, _e = parse_regex(_body, r'^New SMTP DCID (?P<dcid>\d+) ...')
if _e == null { .rule.name = "New SMTP Connection"; ... }

# Pattern 2 (only if pattern 1 didn't match)
if !exists(.rule.name) {
    _m, _e = parse_regex(_body, r'^Delivery start DCID...')
    if _e == null { ... }
}

# Fallback (concerns #125/#146: no rule.name or body duplicate)
if !exists(.rule.name) {
    .parsed_status = "failure"
    .parse_error = "Body pattern not matched"
    .event.dataset = "{vendor}"
    .index_name = "{vendor}-other"
}
```

#### **Tier 3 — Unstructured / Unknown Vendor**

Body completely **random text** atau vendor docs unavailable. Indicators:
- No consistent structure
- Mix of multiple sub-formats
- Vendor docs missing/unclear

**Strategy**: header-only parse + best-effort body extraction. Keep the full raw log only in `.event.original`; do not duplicate the body.

```vrl
# Header parse standar
.timestamp = ...
.observer.ip = ...

# Best-effort extract (lenient regex)
_ip_m, _ie = parse_regex(_body, r'(?P<ip>\d+\.\d+\.\d+\.\d+)')
if _ie == null { .source.ip = string!(_ip_m.ip) }

# Signal soft failure and use the bounded unknown route
.parsed_status = "failure"
.parse_error = "Body unstructured"
.event.dataset = "{vendor}"
.index_name = "{vendor}-other"
```

### Step C — Multi-Format Check

Kalau satu vendor kirim **multiple format** dalam satu log file (e.g. CEF DAN free-form syslog DAN JSON inline), pakai **Section 2 dispatcher** (concern #71/#72):

```vrl
# Section 2a — format detection
if starts_with(_body, "CEF:") {
    # Tier 1 CEF parsing
} else if starts_with(_body, "{") {
    # Tier 1 JSON parsing
} else {
    # Tier 2 regex chain
}
```

### Anti-Patterns

| Anti-Pattern | Why Wrong |
|---|---|
| Tier 2 regex chain untuk body yang actually Tier 1 | Verbose, ga maintainable, satu KV parse cukup |
| Skip assessment, langsung tulis regex | Fail di edge case, butuh refactor besar |
| Header-only (Tier 3) untuk body yang structured | Lose data yang seharusnya bisa di-extract |
| Tier 1 untuk body yang varies per event | KV parse return inconsistent fields |

### Example Comparisons

| Log | Header | Body | Tier | Strategy |
|-----|--------|------|------|----------|
| **IronPort** | ISO + IP + host + tag: | `ICID 123 close`, `Delivery start...`, `MID 456 Subject ""` | **Tier 2** | Regex chain (~15 patterns) |
| **Sequis BA** | ISO + IP + host + tag[pid]: | `[log_type:url] [user:...] [host_ip:...]` | **Tier 1** | Split-by-bracket + merge |
| **Aruba WLC** | BSD + host | KV-like with quirks | **Tier 1** | parse_key_value + post-process |
| **sshd** | BSD + host | `Accepted password for user from IP port N ssh2`, `Failed password...` | **Tier 2** | Regex chain |
| **Cisco ASA** | BSD + host | `%ASA-X-NNNNNN: ...` (numeric event codes) | **Tier 2** | Regex chain by event code |
| **Custom appliance** | varies | random text | **Tier 3** | Header + body_raw |

**Rule of thumb**: Look at 5-10 random samples. Kalau body **konsisten** → Tier 1. Kalau body **predictable per event** → Tier 2. Kalau **chaos** → Tier 3.

---

## Research-First Decision Protocol (concern #103)

**Prinsip**: Untuk ambiguous semantic decisions, AI **harus riset dulu**, bukan langsung tanya user. User final pick-nya, bukan brainstorm partner.

### Ordered Workflow

```
AMBIGUOUS DECISION ENCOUNTERED
         │
         ▼
[1] RESEARCH VENDOR DOCS        ← web search, official spec
         │
         ▼
[2] CROSS-CHECK EXISTING PARSERS ← pattern dominan di repo
         │
         ▼
[3] ANALYZE SAMPLE ASLI          ← bukan synthetic test data
         │
         ▼
[4] FORMULATE 2-3 OPTIONS        ← dengan trade-off konkret
         │
         ▼
[5] PRESENT TO USER              ← recommend 1, user pick
         │
         ▼
    IMPLEMENT CHOSEN OPTION
```

### When to Apply

- **Field mapping semantic ambiguous** — `event.action` vs `rule.name`, outcome derivation, severity class interpretation
- **Vendor format undocumented** atau multiple variants
- **User flag** output irregularity — "kok duplikasi", "kok ada field ini", "kok value sama"
- **Format boundary unclear** — misal CEF dengan embedded syslog, JSON dengan embedded CSV

### When to Skip

- Pure syntax fix (missing `!`, wrong type coercion)
- Compile error dengan error code jelas
- Obvious typo
- Whitespace/formatting cleanup

### Anti-Pattern 1: "Lempeng" (Straight-Line Implementation)

```
❌ BAD: Asumsi langsung → implement → test → "udah jadi ya"
```

**Problem**: Keputusan semantic dibuat tanpa validasi. Misal memaksa `event.outcome = "success"` untuk audit log (violation #87), atau memaksa `event.action = eventName` tanpa cek konteks (duplicate dengan rule.name).

### Anti-Pattern 2: "Raw Question" (Unresearched Ask)

```
❌ BAD: "Ini ambiguous, enaknya gimana ya?"
❌ BAD: "Mau opsi A, B, atau C?" (tanpa explain)
```

**Problem**: User dibebani mikir dari awal, padahal AI punya akses ke docs + existing code. User jadi jawab dengan tebakan juga (atau skip, abandon the fix).

### Correct Pattern

```
✅ GOOD: "Setelah riset [AWS S3 docs](link) + cross-check 3 parser existing
(Fortigate/Sophos/PA pattern = event.action = enforcement), ada 2 opsi:

A) [nama]: [deskripsi 1-2 kalimat + trade-off]
   Pros: [...]  Cons: [...]

B) [nama]: [deskripsi 1-2 kalimat + trade-off]
   Pros: [...]  Cons: [...]

Rekomendasi: B karena [reasoning]. Setuju?"
```

### Real Case Study — CloudTrail `eventName`

| Step | Action | Finding |
|------|--------|---------|
| **1. Research** | Search AWS S3 notification docs | `eventName` format = `{Category}:{SubAction}` (official spec) |
| **2. Cross-check** | Fortigate/Sophos/PA parsers | Pattern: `event.action` = enforcement/operation, `rule.name` = activity |
| **3. Analyze sample** | User's actual log (not synthetic) | Log S3 notification **ga punya** `eventType` field |
| **4. Formulate options** | 3 approaches | A) Revert duplicate, B) Skip action, C) Split by `:` |
| **5. Present** | "Opsi C valid karena structural per AWS docs, recommend C" | User: "gass" |

---

## Duplicate Field Value Detection (concern #104)

### Anti-Pattern

Dua (atau lebih) ECS fields punya **value identik** di output, biasanya karena di-map dari **vendor field yang sama** tanpa semantic distinction.

### Common Examples

| Duplicate Pair | Root Cause | Fix Pathway |
|----------------|------------|-------------|
| `rule.name == event.action` | Copy-paste dari `eventName` / `signature` | Split: action = operation, rule.name = category |
| `event.action == event.outcome` | Vendor field ambiguous (e.g. `action=deny`) | `event.outcome` FORBIDDEN per #87 — hapus |
| `observer.hostname == host.name` | Vendor `hostname` di-map ke keduanya | Pick one (observer.hostname untuk collector, host.name untuk endpoint) |
| `source.ip == destination.ip` | Both default to `0.0.0.0` karena sample analysis skip | Apply #88 deep audit, cari real src/dst di payload |
| `user.name == user.id` | Vendor kasih 1 identifier ambiguous | Pick most-representative, skip other |
| `url.full == url.original` | Vendor punya 1 URL field | Pick one only |

### Detection Script (conceptual)

```bash
# Scan parser output for equal string pairs
jq '[..|select(type=="string")] | group_by(.) | map(select(length>1))' output.json
```

Atau pakai eyeball review tiap output JSON saat testing.

### Fix Workflow

1. **Identify pair**: e.g. `rule.name = "ObjectCreated:Put"` dan `event.action = "ObjectCreated:Put"`
2. **Trigger #103**: research docs, cross-check pattern, analyze
3. **Semantic split**: assign different value atau skip one field
4. **Verify**: output pair now distinct atau only one populated

### Detection Opportunities

- **Test phase**: after `./test-vrl.sh`, review output JSON manually
- **Index conflict**: ES mapper error "cannot index both as text+keyword" sering karena duplicate via different paths
- **User flag**: dashboard filter returning weird count karena same value di 2 fields
- **Static audit**: grep `= _variable` muncul 2x di dalam 1 parser file

### Not All Duplicates Are Wrong

Exceptions (duplication OK):
- `event.original` vs `message` — original raw preserved (concern #33)
- `source.ip` inside `[]` untuk ECS array type → single-element array, bukan duplicate
- Field di root + nested karena ECS nested object (e.g. `.source = {ip: "x"}` + `.source.ip = "x"` setelah flatten)

---

## Rule.name Purity Rules (concern #105)

`rule.name` adalah salah satu field paling penting di SIEM dashboards — biasanya di-filter, di-aggregate, di-group. Karena itu **harus pure**: vendor data atau log content, bukan synthetic invention.

### Anti-Patterns FORBIDDEN

#### A. Composed Synthetic Prefix

```vrl
❌ .rule.name = "Forcepoint Security: " + _act
❌ .rule.name = "Site: " + _name
❌ .rule.name = "Category: " + _category
❌ .rule.name = "paloalto-" + _log_type
❌ .rule.name = "Vulnerability: " + _app
```

**Why wrong**: Prefix added by parser ≠ data dari vendor. Dashboard yang group-by `rule.name` jadi kotor — semua entry punya artificial namespace.

#### B. Static Vendor Branding Fallback

```vrl
❌ if !exists(.rule.name) { .rule.name = "Forcepoint Security" }
❌ } else { .rule.name = "SOCRadar Alert" }
❌ .rule.name = "Flowmon Syslog"   # set unconditionally
❌ .rule.name = "ThreatMon Alert"
❌ .rule.name = "sonicwall-email-alert"
```

**Why wrong**: Static text added when log has no rule data = synthetic. Differentiator info udah ada di `observer.vendor` + `event.dataset`. Better: leave `rule.name` null.

#### C. English Title-Case Labels (Tier 2 syslog)

```vrl
❌ .rule.name = "ICID Close"           # log content = "ICID 123 close"
❌ .rule.name = "DKIM Signed"          # log content = "DKIM: signed"
❌ .rule.name = "New SMTP Connection"  # log content = "New SMTP DCID..."
```

**Why wrong**: Title-case interpretation by parser ≠ raw log verb. Should mirror log content directly.

### ALLOWED Sources for `rule.name`

| Source | Example | Notes |
|--------|---------|-------|
| **Vendor structured field** | `.rule.name = string!(.Rule)` (Palo Alto field [11]) | Direct from log |
| **CEF `name` header** | `.rule.name = string!(parsed.name)` | Standard CEF |
| **Pattern-matched raw verb** | `.rule.name = "close"` (matched `^ICID \d+ close`) | Tier 2 syslog, raw verb |
| **Audit event activity** | `.rule.name = _eventName` (CloudTrail: "ObjectCreated") | When no enforcement |
| **Vendor signature/attack name** | `.rule.name = string!(.attack)` (FortiGate IPS: "Sql Injection") | Direct |

### Differentiator Strategy (no need synthetic prefix)

Untuk distinguish event types tanpa synthetic prefix di `rule.name`:

```
event.dataset    = "vendor.subtype"   ← grouping by source
.type            = "category"          ← high-level type
.subtype         = "specific_action"   ← detail (ONLY if raw log has it!)
event.action     = "operation"         ← what happened
rule.name        = vendor_data_only    ← rule/activity name
```

### `.subtype` Rules (concern #121)

**`.subtype` is OPTIONAL** — only set if the raw log has an actual subtype field:

| ✅ OK (raw log field) | ❌ FORBIDDEN (fabricated) |
|------------------------|--------------------------|
| FortiGate `subtype=app-ctrl` → `.subtype = "app-ctrl"` | `isInteractive == true` → `.subtype = "interactive"` |
| Check Point `product_family` → `.subtype = "threat"` | `serviceSource contains "email"` → `.subtype = "email"` |
| Palo Alto CSV `subtype=start` → `.subtype = "start"` | `Workload` already in `.type` → duplicate `.subtype` |

**Rule**: If the log doesn't have a native subtype/sub-category field → don't invent one.
Data already lives in proper fields (`event.action`, `event.provider`, boolean fields via merge).

### Type/Subtype Strategy for Syslog Parsers (concern #157)

When a syslog device has a **module/facility** field (e.g. Huawei `%%01IKE/5/...`, MikroTik topics), use the **dual-mapping** strategy:

| Field | Source | Purpose | Example |
|-------|--------|---------|---------|
| `.type` | Semantic category | Analyst routing/filtering | `"vpn"`, `"traffic"`, `"auth"` |
| `.subtype` | Raw vendor module (lowercased) | Vendor fidelity (concern #144) | `"ike"`, `"policy"`, `"ssh"` |
| `event.dataset` | `{vendor}.{type}-{subtype}` | Queryable dataset tag | `"huawei-firewall.vpn-ike"` |
| `rule.name` | Mnemonic / event ID | Vendor's event identifier | `"IKE_NEGO_FAIL"` |

**When type == subtype** (no semantic grouping needed): `event.dataset = "{vendor}.{type}"` (no duplication).

**Semantic mapping table per vendor** — define in parser comments:
```vrl
# Huawei Firewall module → semantic type
# IKE, IPSEC → vpn
# POLICY → traffic
# SHELL, CFGLOG → system
# NAT → nat
# (others) → raw module as-is
```

**This is an ALLOWED EXCEPTION to concern #87** because:
1. Raw vendor value is preserved in `.subtype` (concern #144 satisfied)
2. The mapping is defensible (IKE is universally recognized as VPN)
3. It adds real analyst routing value (filter `type:vpn` gets all VPN events)

**Rules**:
- If vendor module maps cleanly to a category → use semantic type + raw subtype
- If vendor "topics" are severity tags (info/warning/error) → do NOT use as type. Derive type from body pattern instead
- Single-purpose parsers (sshd, sudo) → type = functional category (e.g. `"auth"`), NOT process name
- Unknown/new modules → fall through to raw module as type (no subtype needed)

**Applied Parsers**:
| Parser | type source | subtype source |
|--------|-----------|----------------|
| huawei-firewall | semantic from module | raw module |
| huawei-router | semantic from module | raw module |
| huawei-switch | semantic from module | raw module |
| mikrotik | body-pattern-derived | none (topics = severity tags) |
| sophos-utm | semantic from process | raw process / sub field |
| aruba-wlc | semantic from body | raw process |
| sshd | `"auth"` (single-purpose) | none |
| sudo | `"auth"` (single-purpose) | none |

### `syslog_*` Fields (concern #121)

`syslog_timestamp`, `syslog_hostname`, `syslog_severity` etc. are **ONLY produced by syslog parsers** (`parse_syslog()` or syslog header regex). JSON API parsers (Microsoft, AWS, CrowdStrike, SentinelOne, etc.) **NEVER** produce these fields. **Do NOT add `syslog_*` to JSON parser index templates.**

**Example** — SentinelOne entity routes:
```json
{
  "event.dataset": "sentinelone.sites",   ← unique per route
  "rule.name": "Default site",             ← pure vendor data
  "site_id": "...",
  "site_name": "Default site"
}
{
  "event.dataset": "sentinelone.groups",   ← unique per route
  "rule.name": "Default Group",
  "group.id": "...",
  "group.name": "Default Group"
}
```

Dashboard filter `rule.name = "Default site"` ga akan campur dengan groups karena bisa drill-down via `event.dataset`.

### Operational Markers — FORBIDDEN (concern #105/#125)

Previously these were allowed, but are now **FORBIDDEN**:

```vrl
❌ .rule.name = "Parse Error"          # use parsed_status + parse_error instead
❌ .rule.name = "Unknown Event Type"   # just don't set rule.name at all
❌ .rule.name = "Unparsed event"       # same — fallback = no rule.name
```

**Parse failure signaling** HANYA via:
- `parsed_status = "failure"`
- `parse_error = "reason description"`

`rule.name` is ONLY for real vendor event data. Never for parser state.

### When No Rule Data Exists

**Don't force fallback** — leave `rule.name` null. Dashboards that filter `rule.name` will simply not show these events (which is correct — they don't have rule semantics).

```vrl
✅ if exists(parsed.name) { .rule.name = string!(parsed.name) }
   # else: rule.name stays null
```

### Audit Pattern (no enforcement = activity in rule.name)

For audit logs (CloudTrail S3, Forcepoint admin Log On/Off):
- No "decision" was made by device (no allow/deny)
- Activity itself IS the rule.name
- Skip `event.action` di branch ini

```vrl
✅ # CloudTrail S3 notification
.rule.name = string!(_event_name_parts[0])  # "ObjectCreated"
.event.action = downcase(string!(_event_name_parts[1]))  # "put"

✅ # Forcepoint admin audit (4-pipe Security)
.rule.name = _sec_act   # "Log On"
# No .event.action assignment (no enforcement)
```

### Detection (audit your parser)

```bash
# Composed synthetic
grep -nHE '\.rule\.name\s*=\s*"[^"]+"\s*\+' vrl-parsers/**/*.vrl

# Static vendor branding (excluding operational markers)
grep -nHE '\.rule\.name\s*=\s*"[^"+]+"\s*$' vrl-parsers/**/*.vrl | \
    grep -v "Parse Error\|Unknown Event\|parse-failed"
```

Both should return **only vendor-data-derived** values atau operational markers. Anything else = anti-pattern.

---

## 🔤 Snake_case with CamelCase Boundary Splitting (concern #43 revised)

**Problem**: Standard snake_case normalization (`downcase` + replace non-alnum) loses camelCase word boundaries:
- `NameField` → `namefield` ❌ (should be `name_field`)
- `mailUuid` → `mailuuid` ❌ (should be `mail_uuid`)
- `deviceTranslatedAddress` → `devicetranslatedaddress` ❌ (should be `device_translated_address`)

**Fix**: 2-step pattern — insert `_` at camelCase boundaries BEFORE downcasing:

```vrl
# Step 1: Insert _ at camelCase boundaries (lowercase→uppercase transition)
_camel = replace(_ks, r'([a-z0-9])([A-Z])', "${1}_${2}")
# Step 2: Standard downcase + replace non-alnum
_snake = replace(downcase(_camel), r'[^a-z0-9]+', "_")
# Step 3: Strip leading/trailing underscores
_snake = replace(_snake, r'^_|_$', "")
```

### Examples

| Input Key | After Step 1 | After Step 2 | Final |
|-----------|-------------|-------------|-------|
| `NameField` | `Name_Field` | `name_field` | `name_field` ✅ |
| `mailUuid` | `mail_Uuid` | `mail_uuid` | `mail_uuid` ✅ |
| `deviceTranslatedAddress` | `device_Translated_Address` | `device_translated_address` | `device_translated_address` ✅ |
| `MandoAnj\|ng` | `Mando_Anj\|ng` | `mando_anj_ng` | `mando_anj_ng` ✅ |
| `@timestamp` | (skipped) | (skipped) | `@timestamp` ✅ |

### Vendor raw key casing — NO blanket snake_case (concern #177 revised, supersedes #43 normalization)

Vendor raw fields must keep vendor-original naming/casing. ECS mapping is a **copy/enrichment**, not a rename.

1. **Vendor raw passthrough → keep original key name.** Do not run `map_keys()`/`for_each(keys(.))` to snake_case vendor keys, including JSON catch-all leftovers.
2. **ECS projection → copy only.** Example: `.source.ip = .ClientIP`; keep `.ClientIP` unless it is a runtime wrapper/path conflict.
3. **Cleanup only runtime/helper/conflict fields.** Allowed deletes: `.message`, scalar Vector `.host`/`.file` after extraction, temp fields, CEF `csNLabel`/`csN` after label mapping (#179), invalid typed-field cleanup.
4. **Custom derived fields may use snake_case.** Examples: `parser_version`, `index_name`, `office_hours_status`, `event_age`, parser-created helper arrays. These are not direct vendor raw renames.
5. **No automatic JSON flatten-to-snake.** If mapping-safe retention is needed, preserve nested vendor object/array as-is or create explicit derived helpers with documented names while keeping raw source.

Deprecated:
- Concern #43 blanket root-key snake_case normalization.
- Concern #177 previous `map_keys()` passthrough normalization default.
- Manual `for_each(keys(.))` snake loops for vendor raw names.

**Discovered in**: Trend Micro TMES parser (2026-05-01) — CEF `translate_custom_fields: true` produces camelCase field names from csNLabel values.

---

## 📦 JSON-in-CEF Parsing (concern #106)

**Problem**: CEF extension fields (especially `cs4`/`cs6` via `translate_custom_fields: true`) often contain **JSON array/object as a string value**:

```
cs4=[{"fileName":"noname"},{"fileName":"doc.pdf","sha256":"abc123"}]
cs6=["https://example.com/url1","https://example.com/url2"]
```

After `parse_cef()`, these become escaped string blobs in the output:
```json
"attachments": "[{\"fileName\":\"noname\"},{\"fileName\":\"doc.pdf\",\"sha256\":\"abc123\"}]"
```

This is ugly, unsearchable in OpenSearch, and not useful for dashboards.

**Fix**: Parse JSON strings into actual arrays/objects with `parse_json()` + fallback:

```vrl
# Pattern for each JSON-in-CEF field
if exists(.attachments) {
    _att_str = string!(.attachments)
    _att_parsed, _att_err = parse_json(_att_str)
    if _att_err == null { .attachments = _att_parsed } else { .attachments = _att_str }
}
```

### Output After Fix

```json
"attachments": [
    {"fileName": "noname"},
    {"fileName": "doc.pdf", "sha256": "abc123"}
]
```

### When to Apply

- CEF custom fields (`cs1`-`cs6`, `cn1`-`cn3`) with JSON content
- Vendor fields containing serialized JSON (attachment lists, URL arrays, policy objects)
- Any field where value starts with `[` or `{` and represents structured data

### Safety

The `parse_json()` fallback pattern keeps the original string if parsing fails — no data loss. This is safe to apply broadly to any suspected JSON field.

**Anti-pattern**: Keeping JSON as escaped string → ugly output, can't search per-element in OpenSearch, no field-level aggregation.

**Discovered in**: Trend Micro TMES parser (2026-05-01) — `cs4` (attachments) and `cs6` (embeddedUrl) fields contain JSON arrays.

---

## 📡 Syslog Header Extraction: `syslog_timestamp` + `syslog_ip`/`syslog_hostname` (concern #107)

### The 3-Layer Problem

Syslog-transported logs (CEF, KV) have **3 different layers** of metadata:

```
┌──────────────────────────────────────────────────────────────┐
│  Layer 1: .host (Vector transport metadata)                  │
│  → Siapa yg connect ke Vector port                           │
│  → TIDAK ada di raw log, cuma Vector metadata                │
│  → Captured by concern #35 → observer.ip/observer.hostname   │
├──────────────────────────────────────────────────────────────┤
│  Layer 2: Syslog header (di raw message)                     │
│  → "2026-05-02T07:36:11+00:00 192.168.98.101 fw-mgmt CEF:"  │
│  →  ^^^^^^^^^^^^^^^^^^^^^^^^^^^^ timestamp                   │
│  →                             ^^^^^^^^^^^^^^ IP             │
│  →                                            ^^^^^^^ host  │
│  → Ditulis oleh syslog relay/forwarder                       │
│  → WAJIB extract ke: syslog_timestamp, syslog_ip,            │
│                      syslog_hostname                          │
├──────────────────────────────────────────────────────────────┤
│  Layer 3: Log content fields                                 │
│  → rt=1777708046000, origin=192.168.98.12                    │
│  → Actual device event time + device identity                │
│  → rt/eventtime → .timestamp (concern #108)                  │
│  → origin/dvchost → observer.ip/observer.hostname            │
└──────────────────────────────────────────────────────────────┘
```

### VRL Pattern A: CEF Header Token Loop (Section 2b)

```vrl
# In Section 2, after split at "CEF:"
if contains(original_msg, "CEF:") {
    _parts = split(original_msg, "CEF:", limit: 2)
    _header = string!(_parts[0])
    _cef_msg = "CEF:" + string!(_parts[1])

    # Extract ALL syslog header fields: timestamp + IP + hostname
    _hdr_tokens = split(strip_whitespace(_header), " ")
    for_each(_hdr_tokens) -> |_, _tok| {
        _ts = to_string(_tok)
        if _ts != "" {
            if contains(_ts, "T") && contains(_ts, ":") {
                # ISO 8601 timestamp token
                _syslog_ts, _sterr = parse_timestamp(_ts, "%Y-%m-%dT%H:%M:%S%:z")
                if _sterr == null { .syslog_timestamp = _syslog_ts }
            } else if !contains(_ts, ":") {
                if is_ipv4(_ts) {
                    .syslog_ip = _ts
                } else {
                    .syslog_hostname = _ts
                }
            }
        }
    }
}
```

### VRL Pattern B: `parse_syslog()` Parsers (Section 2b)

Parsers yang pakai `parse_syslog()` (syslog, KV wrapped in syslog) HARUS save `parsed.timestamp` ke `.syslog_timestamp` **SEBELUM merge** — kalau ga, syslog header time hilang di-overwrite oleh merge + device event time di Section 3.

```vrl
parsed, err = parse_syslog(original_msg)
if err == null {
    _parse_ok = true
    # ⚠️ Save syslog header timestamp BEFORE merge overwrites it
    if exists(parsed.timestamp) {
        .syslog_timestamp = parsed.timestamp
    }
    . = merge(., object(parsed), deep: true)
    .event.original = original_msg
}
```

**Why**: `parse_syslog()` returns `{timestamp: ..., hostname: ..., ...}`. After `merge(., object(parsed))`, `.timestamp` = syslog header time. Lalu Section 3 overwrite `.timestamp` dengan device event time. Tanpa save ke `.syslog_timestamp` dulu, syslog header time **hilang** dan clock skew detection **ga mungkin**.

### Index Template

```json
"syslog_timestamp": { "type": "date" },
"syslog_ip": { "type": "ip" }
```

`syslog_hostname` auto-mapped as `keyword` via dynamic template.

### Examples

| Raw Header | `syslog_timestamp` | `syslog_ip` | `syslog_hostname` |
|-----------|-------------------|-------------|-------------------|
| `2026-05-02T07:36:11+00:00 192.168.98.101 192.168.98.101 CEF:` | `2026-05-02T07:36:11Z` | `192.168.98.101` | _(none)_ |
| `2026-05-02T07:36:11+00:00 192.168.98.101 fw-mgmt CEF:` | `2026-05-02T07:36:11Z` | `192.168.98.101` | `fw-mgmt` |
| `CEF:0\|Check Point\|...` (no header) | _(none)_ | _(none)_ | _(none)_ |

**Discovered in**: Check Point NGFW parser (2026-05-02) — `origin=` identifies gateway, syslog header identifies management server/relay. `rt` was 11 minutes ahead of syslog header — clock skew only detectable with `syslog_timestamp` baseline.

---

## ⏰ Timestamp Hierarchy (concern #108 — REVISED 2026-05-05)

### 4-Layer Architecture

```
┌──────────────────────────────────────────────────────────────┐
│  @timestamp = now()                                          │
│  → ALWAYS. Kapan Vector process/ingest log ini               │
├──────────────────────────────────────────────────────────────┤
│  .event.created = device event time (SOURCE OF TRUTH)        │
│  → Source: rt, eventtime, HRT, createdAt, eventTime, dll     │
│  → ECS standard field — kapan event TERJADI di device        │
│  → May be skewed jika device clock ga NTP-synced             │
├──────────────────────────────────────────────────────────────┤
│  .syslog_timestamp = syslog header/relay timestamp           │
│  → ALWAYS preserved (syslog sources only)                    │
│  → NTP-synced relay — more reliable than device clock        │
│  → Baseline untuk clock skew + ingestion delay detection     │
├──────────────────────────────────────────────────────────────┤
│  .timestamp = QUERYABLE field (dashboard/sort/correlate)     │
│  → Priority: syslog_timestamp > event.created                │
│  → Syslog parsers: overridden by syslog_timestamp            │
│  → JSON parsers:   stays as event.created (no syslog header) │
└──────────────────────────────────────────────────────────────┘
```

### Multi-type & envelope rule (per-type event-time)

- **Tiap event type/module punya field event-time SENDIRI.** Parser multi-tipe WAJIB map field event-time PER tipe → `.event.created` → `.timestamp`. Contoh (Bitdefender GravityZone Push): `new-incident`→`created`, `aph`→`last_blocked`, `av`/`fw`→`last_blocked`/detection field. Map cuma SATU field = tipe lain `event.created` = **null** (silent under-parse — keliatan success padahal bolong).
- **Envelope/wrapper/transport timestamp → `event.ingested`, JANGAN `event.created`.** JSON-RPC / webhook / Vector `http_server` punya `timestamp` di LUAR event (kapan collector terima push) = collection time, telat detik–menit dari kejadian. Itu BUKAN waktu event terjadi. `event.created` = device event time ONLY.
- **Offset TZ cuma untuk device-local timestamp.** JANGAN subtract/add offset ke `now()` atau Vector-receive-time fallback (sudah UTC) → malah merusak nilai yang udah benar.
- **Red flag (Step 7.5):** di event SUCCESS, `event.created`/`.timestamp` = null, ATAU `.timestamp ≈ @timestamp` (sama sampai detik/ms) → field event-time vendor ke-skip (fallback ke `now()`/ingest). Cari & map field aslinya. Lihat concern #172.

### Phase 1 — Section 2/3: Device Event Time → event.created

```vrl
# Parse device-specific event time field → .event.created → .timestamp
if exists(.rt) {
    _rt_raw = string(.rt) ?? ""    # concern #129: post-merge CEF field
    _rt_ms, _rt_err = to_int(_rt_raw)
    if _rt_err == null {
        _rt_secs_f = _rt_ms / 1000
        _rt_secs = to_int(_rt_secs_f)
        .event.created = from_unix_timestamp!(_rt_secs, unit: "seconds")
        .timestamp = .event.created
    }
}
```

**WAJIB**: `.event.created = X` dulu, BARU `.timestamp = .event.created`. JANGAN langsung `.timestamp = X`.

### Phase 2 — Section 8: syslog_timestamp Override + @timestamp

```vrl
# --- 8. TIMESTAMP (concern #108) ---
."@timestamp" = now()
# Prefer syslog_timestamp (NTP-synced relay) over device time for .timestamp
if exists(.syslog_timestamp) {
    .timestamp = .syslog_timestamp
}
```

**Kenapa syslog_timestamp override?** Device clock bisa skewed (observed: Check Point 11 min fast). Syslog relay biasanya NTP-synced → more reliable untuk timeline/dashboard/cross-vendor correlation. `.event.created` tetap nyimpen device time asli untuk audit trail.

**Exception**: `hsm-syslog.vrl` — skip Phase 2 karena `.syslog_timestamp` belum timezone-corrected (parse_syslog K8s timezone hack).

**JSON parsers** (API pull, no syslog header): Phase 2 ga ke-trigger → `.timestamp` tetap `.event.created`.

### Device Event Time Field Names (per vendor)

| Vendor | Field | Format |
|--------|-------|--------|
| Check Point | `rt` | epoch milliseconds |
| Palo Alto | `rt`, HRT | epoch ms / ISO 8601 |
| FortiGate | `eventtime` | epoch nanoseconds |
| FortiWeb | `eventtime`, `start` | epoch ns / BSD |
| F5 ASM | `rt` | `MMM dd YYYY HH:MM:SS` |
| Trend Micro | `rt` | ISO 8601 |
| AWS CloudTrail | `eventTime` | ISO 8601 Z |
| AWS GuardDuty | `time` | ISO 8601 Z |
| CrowdStrike | `timestamp` | ISO 8601 Z |
| SentinelOne | `createdAt` | ISO 8601 Z |
| Kaspersky | `timestamp` | from syslog |
| Aruba | BSD syslog header | BSD (no year) |
| IronPort | syslog header | ISO 8601 |

### Use Cases

| Metric | Formula | Detects |
|--------|---------|--------|
| Clock skew | `.event.created` - `.syslog_timestamp` | Device clock ahead/behind |
| Ingestion delay | `@timestamp` - `.syslog_timestamp` | Pipeline lag |
| Timeline accuracy | `.timestamp` (= syslog_timestamp if available) | Best query time |

**Discovered in**: Check Point (2026-05-05) — `rt` was 11 minutes ahead of syslog header. Using `syslog_timestamp` for `.timestamp` = accurate timeline. `event.created` preserves device time for clock skew detection.

**Applied**: 2026-05-05, 34 parsers (23 syslog override + 10 JSON passthrough + 1 HSM skip), 29 index templates (`event.created: date` added).

---

## IP Validation Before ES Sink (Concern #110)

**Problem**: Truncated or malformed IP addresses (e.g. `192.168.8`, `192.168.86.`, empty strings) reaching OpenSearch `ip` type fields cause `mapper_parsing_exception`. OpenSearch's bulk API rejects the **entire batch** when even one document has an invalid IP — observed batch sizes of 374 to 2,694 events dropped per failure.

**Cascading impact**: Batch rejection → Vector retry with exponential backoff → during retry new logs keep arriving → backlog builds → pipeline delay grows to hours. One bad IP address can cause 2-3 hour ingestion delay across ALL log sources.

**Root causes**:
- Syslog message truncation at MTU boundary → partial IP (e.g. `192.168.8` instead of `192.168.8.1`)
- CEF key=value boundary mis-split → trailing dot (e.g. `192.168.86.`)
- Vendor bug sending hostname where IP expected
- Space-appended values (e.g. `172.20.0.101 (Mamer-PC)`)

### Mandatory Pattern (Section 5 — DEFAULTS)

Place AFTER fallback IP assignment, BEFORE Section 6:

```vrl
# Sanitize IP fields — validate before sending to ES (concern #110, revised by #129)
_sip = string(.source.ip) ?? "0.0.0.0"          # concern #129: post-defaults field = typed
if contains(_sip, " ") { _sip = string(split(_sip, " ", limit: 2)[0]) ?? "0.0.0.0" }
if !(is_ipv4(_sip) || is_ipv6(_sip)) { _sip = "0.0.0.0" }
.source.ip = _sip
_dip = string(.destination.ip) ?? "0.0.0.0"      # concern #129: post-defaults field = typed
if contains(_dip, " ") { _dip = string(split(_dip, " ", limit: 2)[0]) ?? "0.0.0.0" }
if !(is_ipv4(_dip) || is_ipv6(_dip)) { _dip = "0.0.0.0" }
.destination.ip = _dip
```

### What it validates
| Input | `is_ipv4()` | Result |
|-------|-------------|--------|
| `192.168.1.1` | ✅ | Pass through |
| `192.168.8` | ❌ | → `0.0.0.0` |
| `192.168.86.` | ❌ | → `0.0.0.0` |
| `172.20.0.101 (Mamer-PC)` | — | Split → `172.20.0.101` ✅ |
| `::1` | ✅ (v6) | Pass through |
| `abc.def` | ❌ | → `0.0.0.0` |

**Applied**: 2026-05-05, all 34 parsers.

---

## Standardized Section Numbering (Concern #111)

All VRL parsers use a consistent `# --- N. TITLE ---` comment format with the following 9-section template:

```
# --- 1. SAVE ORIGINAL MESSAGE ---
# --- 2. PARSE {FORMAT} ---           (sub-sections: 2a, 2b, 2c...)
# --- 3. ECS MAPPINGS ---             (skipped in simple parsers)
# --- 4. POST-ECS CLEANUP ---         (empty→null + compact)
# --- 5. DEFAULTS ---                 (ecs.version, fallback IPs, IP sanitize)
# --- 6. CONVERT BOOLEANS TO STRINGS ---  (JSON parsers ONLY — concern #116)
# --- 7. CLEANUP ---                  (del .host/.message/.file)
# --- 8. TIMESTAMP ---                (concern #108)
# --- 9. OFFICE HOURS DETECTION ---
```

### Rules
- **Section 2 sub-sections**: Complex parsers may have 2a (pre-extract), 2b (parse), 2c (merge), etc.
- **Sections 1-3**: Vendor-specific — vary per parser (Section 3 may be absent in simple parsers)
- **Sections 4-9**: Standardized — same across ALL parsers, same order, same logic
- **Section 6**: JSON parsers only (`parse_json` output can contain booleans). CEF/KV/syslog/CSV parsers SKIP — replaced with comment (concern #116)
- **Skipped sections**: Simple parsers (e.g. named, hsm) may skip 3 and/or 4, but numbering of present sections stays consistent
- **Comment style**: Always `# --- N. TITLE ---` (no separator lines, no `# ===` blocks for sections)
- **New parsers**: MUST follow this template exactly

**Applied**: 2026-05-05, all 34 parsers standardized. 2026-05-06: Section 6 revised to JSON-only (concern #116).

---

## Parser Optimization: Boolean, KV, map_values (Concerns #116-#118)

Three optimizations discovered during final audit (2026-05-06):

### #116 — Skip boolean conversion for non-JSON parsers
`parse_cef()`, `parse_key_value()`, `parse_syslog()`, `parse_csv()` produce only strings — never booleans. The `map_values(recursive: true)` boolean→string conversion is a wasted recursive tree walk for 21 non-JSON parsers. **Rule**: JSON parsers → keep, all others → remove. Detail → **[vrl-performance.md](vrl-performance.md)** section #116.

### #117 — parse_key_value replaces multiple parse_regex
When extracting ≥3 `key="value"` pairs from the same string, use `parse_key_value()` instead of N individual `parse_regex()` calls. Example: Kaspersky RFC 5424 SD — 7 regex → 1 `parse_key_value`. Detail → **[vrl-performance.md](vrl-performance.md)** section #117.

### #118 — Combine multiple map_values passes
If parser needs both empty→null and boolean→string, do it in 1 `map_values(recursive: true)` call, not 2 separate passes. Each pass = full tree walk. Detail → **[vrl-performance.md](vrl-performance.md)** section #118.

---

## 🔄 Syslog Routing & Fallback Pattern (concern #125, REVISED 2026-05-28)

**Problem**: Syslog parsers have **2-stage parsing**: (1) header regex → extract timestamp/hostname/process, (2) body regex/KV/JSON → extract event-specific fields. Misrouted logs (wrong vendor entirely) must be separated from legitimate parse failures (correct vendor, unrecognized body pattern).

**Rule**: Syslog parsers MUST use a **3-tier routing strategy**:

| Stage | Condition | `index_name` | `parsed_status` |
|-------|-----------|--------------|------------------|
| Header match + body match | Full success | `{vendor}` or finite typed/grouped route | `success` |
| Header match + body fail | Correct vendor, unknown event type | `{vendor}-other` | `failure` |
| Header fail (stage 1) | Format mismatch / misrouted log | `failed-parse` | `failure` |

> ⚠️ **REVISED**: Header fail route ke `failed-parse`. Header success/body fail route ke `{vendor}-other`.
> Alasan: header mismatch = format beda total (misroute). Body failure tetap mempertahankan header fields, tetapi dipisahkan dari success route agar failure dapat dimonitor tanpa mencampur event berhasil.

**Fields on header fail** (tier 3):
- `parsed_status = "failure"`
- `parse_error = "Header regex failed"` (atau specific reason)
- `index_name = "failed-parse"` — separated from main vendor index

**Fields on body fail** (tier 2 — soft fail):
- `parsed_status = "failure"`
- `parse_error = "reason"` — specific error description
- `event.dataset = "{vendor}"` — bare dataset; type remains unknown
- `index_name = "{vendor}-other"` — bounded soft-failure route; header data preserved

**JANGAN** pakai `rule.name` untuk parse status — itu bukan data log, tapi state internal parser.
**JANGAN** set `.message` di fallback — `event.original` sudah punya raw log lengkap, duplikat = buang storage.
**JANGAN** set `.type` di fallback — meaningless tanpa body parse.

**Fields on success**: MUST also set `parsed_status = "success"`.

**`index_name` rule**: Success defaults to `{vendor}`; an explicitly finite typed/grouped route is optional. Unknown/unclassified body routes to `{vendor}-other`. Never concatenate arbitrary raw type/module values. Header fail routes to `failed-parse`.

### Pattern

```vrl
# Stage 1: Header
_hdr, _hdr_err = parse_regex(original_msg, r'...')

if _hdr_err != null {
    # HARD FAIL — format mismatch / misrouted log
    .parsed_status = "failure"
    .parse_error = "Header regex failed"
    .index_name = "failed-parse"
}

if !exists(.parse_error) {
    # Header fields extracted (these survive even if body fails)
    .observer.hostname = string!(_hdr.host)
    .syslog_timestamp = _ts
    .event.created = _ts
    .timestamp = _ts          # Phase 1 (concern #108) — ensures timestamp always present

    _body = string!(_hdr.body)

    # Stage 2: Body parse (vendor-specific regex/KV/JSON)
    _body_m, _body_err = parse_regex(_body, r'...')

    if _body_err == null {
        # SUCCESS — full parse
        # ... extract all fields ...
        # Direct-copy native vendor type/subtype only; never fabricate placeholders.
        # if exists(.native_type) { .type = string(.native_type) ?? "" }
        # if exists(.native_subtype) { .subtype = string(.native_subtype) ?? "" }
        .event.dataset = "{vendor}" # append direct-copied type only when it exists
        .index_name = "{vendor}"
        .parsed_status = "success"
    } else {
        # SOFT FAIL — header OK, body unparsed
        # Header fields (observer.hostname, syslog_timestamp, etc.) already set above
        # Raw log preserved in .event.original — no .message duplicate needed
        .parsed_status = "failure"
        .parse_error = "Body regex did not match {Vendor} structured pattern"
        .event.dataset = "{vendor}"
        .index_name = "{vendor}-other"
    }
}
```

### Why body fail uses `{vendor}-other`?

1. **Header value** — `observer.hostname`, `syslog_timestamp`, `process.name` remain available for correlation and triage.
2. **Separation** — failures do not contaminate successful vendor events or hard-failure routes.
3. **Queryable signal** — growth in the bounded `-other` route identifies missing body patterns.

### When TO use `failed-parse`

- **Syslog**: header regex fails completely (format doesn't match → misrouted log from wrong source)
- **CEF**: `parse_cef()` fails (no `CEF:` marker, format broken)
- **JSON**: `parse_json()` fails (invalid JSON = genuinely corrupt)
- **KV**: no `key=value` pattern found at all

> **Rationale**: Header fail = beda format total. Ga ada field berguna di-extract (no hostname, no timestamp). Event.original tetap preserved di failed-parse index untuk debugging routing.

### Applied Parsers (ALL syslog parsers — REVISED 2026-05-28)

| Parser | Header fail | Body fail | Success |
|--------|------------|-----------|---------|
| ALL syslog parsers | `failed-parse` | `{vendor}` | `{vendor}` |

Parsers updated: airwatch, aruba-wlc, beyondtrust, cisco-wlc, database, dell-powerscale, ezeelogin, fortisiem, hsm, huawei-firewall, huawei-router, huawei-switch, ironport, kafka, linux, maxcompute, mikrotik, proxmox, safeline, sonicwall, sophos-utm, sshd, sudo, vmware.

### Cross-reference

- Concern #3: Failed parse handling (CEF/JSON/KV only — syslog uses soft fallback)
- Concern #71: Section 2 architecture (adapter layer)
- Concern #102: Syslog structural assessment (header format + body tier)
- Concern #107: Syslog header preservation (syslog_timestamp, syslog_hostname)

---

## Concern #127 — parse_syslog() vs Regex Decision

| Condition | Use | Reason |
|-----------|-----|--------|
| Log has `<PRI>` prefix (e.g. `<134>May 9...`) | `parse_syslog()` | RFC3164/5424 compliant |
| Relay format: `ISO_TS IP HOST TAG: BODY` (no `<PRI>`) | Regex | `parse_syslog()` will FAIL without `<PRI>` |

Both are equally performant — single operation. Choice is based on format, NOT performance.

**Our relay format** (Vector syslog source → Vector parser):
```
2026-05-08T17:32:35+00:00 10.1.246.190 hostname tag: {body}
```
→ Always **regex** (no `<PRI>` after relay strips it).

---

## Concern #128 — rule.name vs event.action Separation

**`rule.name`** = event name / identifier (APA yang terjadi). Ini primary field.
**`event.action`** = action verb from SEPARATE vendor field (kalau ada).

**Rules:**
- Kalau vendor cuma punya 1 field (e.g. `action_name`) → masuk `rule.name` SAJA
- `event.action` HANYA di-set kalau ada field vendor TERPISAH yang memang verb/action
- JANGAN duplicate: `.event.action = X; .rule.name = X` ← HARAM (concern #104)
- Kalau ragu field mana → masuk `rule.name` (karena itu primary identifier)

**Examples:**
- Backoffice `action_name: "GET_KYC_DETAIL"` → `.rule.name` only (itu event name)
- Check Point `act: "Accept"` + `rule_name: "Allow_Internal"` → `.event.action = "Accept"`, `.rule.name = "Allow_Internal"` (2 field berbeda)

---

## Concern #126 — Post-Parse Field Sanity Check (Step 7.5)

**MANDATORY 2-LAYER VERIFICATION** setelah parser PASS test (Step 7). Berlaku untuk SEMUA format (CEF, JSON, Syslog, KV).

---

### Layer 1 — Structural Check (field existence + type)

Cek apakah critical fields ADA dan type-nya benar di output JSON:

| Field | Check | Required For |
|-------|-------|--------------|
| `.type` | exists, string, bukan empty | All parsers |
| `.rule.name` | exists di SUCCESS path (bukan di fallback) **ONLY jika extractable dari vendor data tanpa concatenation** — kalau event type ga punya rule/signature field, biarkan unset (concern #105) | All parsers |
| `.event.dataset` | exists, format `{vendor}.{type}` | All parsers |
| `.timestamp` | exists, type date | All parsers |
| `.event.created` | exists, type date | All parsers |
| `.event.original` | exists (raw message preserved) | All parsers |
| `source.ip` / `destination.ip` | kalau ada, valid IP format | If log has IP data |
| `observer.ip` / `observer.hostname` | exists | Syslog WAJIB, JSON optional |
| `.index_name` | exists, non-empty | All parsers |

---

### Layer 2 — Semantic/Quality Check (value correctness)

Review VALUE di output apakah sudah proper:

| Check | IMPROPER Example | Fix |
|-------|-----------------|-----|
| `.type`/`.subtype` — benar category? | Numeric ID "12345", random string | Hardcode if single-purpose, hapus subtype if no data |
| `.subtype` — ada natural data? | Forced dari signature ID / alert name | **Hapus** — jangan paksain |
| `.rule.name` — pure vendor data? | Static "Unknown X Event" | Hapus atau `.parse_error` |
| `.rule.name` — bukan duplicate? | `rule.name == subtype` | Split per #104, hapus duplicate |
| `.event.action` — direct copy/preserve? | "allow" → "success" | Direct copy only; no value translation (#87) |
| Fallback → `parsed_status`? | Static rule.name/type di fallback | `parsed_status = "failure"` + `parse_error = "reason"` |
| Duplicate detection | 2 field isi sama | Hapus salah satu |
| Source/dest semantic | Client IP di destination.ip | Swap to correct position |
| Timestamp sanity | 1970 (epoch fallback) or future year | Fix parse format |
| `.type` in `index_name` | unrecognized value risks unbounded routing | Omit fabricated type; route to `vendor-other` |
| Empty nested objects | `source: {}`, `event: {}` | Cleanup — hapus empty objects |
| Unparsed nested JSON | Field masih string JSON / raw object | Extract/flatten yang relevan |
| Missed fields | Raw input punya field penting tapi output ga ada | Map ke ECS atau flat root |

---

### Decision Rules

```
IF vendor log has module/facility field (e.g. Huawei %%MODULE, MikroTik topics):
  → .type = semantic category (vpn, traffic, system, auth) — concern #157
  → .subtype = raw module lowercased (preserves raw per concern #144)
  → event.dataset = "{vendor}.{type}-{subtype}" when different
  → rule.name = mnemonic / vendor event ID
  → Unknown modules → type = raw module (no subtype)

IF vendor "topics" or tags are severity labels (info/warning/error):
  → Do NOT use as .type — these are log levels, not functional categories
  → Derive .type from body pattern matching instead

IF single-purpose parser (one function only, e.g. sshd, sudo):
  → .type = functional category (e.g. "auth"), NOT process/vendor name
  → .subtype = DO NOT SET (nothing to differentiate)

IF no natural vendor data exists for .type/.subtype:
  → .type = hardcoded vendor category IF single-purpose device (e.g. "ips" for IPS)
  → .subtype = DO NOT SET
  → jangan paksain random field jadi subtype

IF fallback/unknown branch (body fail, header OK — concern #125):
  → .parsed_status = "failure"
  → .parse_error = "reason description"
  → JANGAN set .rule.name SAMA SEKALI (no static text)
  → JANGAN set .type dengan "unknown"
  → Syslog parsers: index_name tetap flat vendor name (soft fail — header data preserved)

IF header fail (format totally unrecognized — concern #125):
  → .parsed_status = "failure"
  → .parse_error = "Header regex failed"
  → index_name = "failed-parse" (hard fail — misrouted log)

IF nested JSON field masih string:
  → parse_json() dan extract relevant sub-fields
  → ATAU flatten ke root kalau simple object

IF field exists di raw tapi missing di output:
  → audit apakah field penting (IP, user, action, timestamp)
  → kalau penting → tambah mapping
  → kalau noise → OK to skip
```

### Trigger

- Step 7.5 WAJIB dilakukan setiap kali parser baru dibuat
- Juga WAJIB saat ada perubahan field mapping di parser existing
- IF any finding → fix parser → re-test (Step 7) → re-review (Step 7.5)
- Loop sampai BOTH layers PASS

---

## KV Parsing Safety — `parse_key_value()` Behavior (concern #142)

> 📋 Reference for ALL KV parsers. Explains when `parse_key_value()` is safe, when it leaks, and the prevention pattern.

### How `parse_key_value()` handles delimiters

| Value Format | Delimiter in Value? | Result | Safe? |
|-------------|---------------------|--------|-------|
| `key="value with spaces"` | Space (field delimiter) in quoted value | ✅ Correct: `"value with spaces"` | ✅ |
| `key="error: x=5 y=10"` | `=` (KV delimiter) in quoted value | ✅ Correct: `"error: x=5 y=10"` | ✅ |
| `url="https://x.com?a=1&b=2"` | `=` in URL query string | ✅ Correct: full URL preserved | ✅ |
| `msg="reason=timeout session=expired"` | Multiple `=` in quoted value | ✅ Correct: full string | ✅ |
| `key="he said \"hello\" there"` | Escaped quotes inside value | ✅ Correct: `he said "hello" there` | ✅ |
| `nested="{\"k\": \"v\"}"` | JSON inside quoted value | ✅ Correct: JSON string preserved | ✅ |

### When it LEAKS (phantom booleans)

| Scenario | Input | Output | Problem |
|----------|-------|--------|---------|
| **Unquoted space** | `key=hello world next=val` | `key="hello"`, phantom `world=true` | Space splits value |
| **Truncated quote** | `key="truncated val` | `key="\"truncated"`, phantom `val=true` | Missing close quote |
| **Empty value** | `key= next=val` | `key="next=\"val\""` | Greedy — absorbs rest |

### Key insight

**Quoted values = SAFE regardless of delimiter content.** `parse_key_value()` respects quote boundaries.

**Unquoted values = ONLY safe if value contains NO field delimiter (space by default).**

### Prevention pattern (concern #142)

```vrl
# Immediately after parse_key_value(), before merge.
# Any boolean is a phantom from corruption; fail-route, never silently continue.
_kv_clean = compact(map_values(object(parsed)) -> |value| { if is_boolean(value) { null } else { value } })
if length(_kv_clean) != length(object(parsed)) {
    .parsed_status = "failure"
    .parse_error = "KV parse rejected: malformed bare tokens"
    .index_name = "failed-parse"
} else {
    . = merge(., _kv_clean, deep: true)
}
```

### When to apply

- **ALL KV parsers** — even vendors that consistently quote (Sophos, FortiGate KV), because log truncation (syslog MTU) can still create phantoms. Route phantom-bearing events to `failed-parse`.
- **NOT** for CEF/syslog/CSV/JSON parsers (different parsing mechanisms, no phantom risk)

### Vendor safety assessment

| Vendor KV | Always Quotes? | Phantom Risk | Prevention Needed? |
|-----------|----------------|--------------|-------------------|
| Sophos XG | ✅ Yes (all values with spaces) | Very Low | ✅ Yes (MTU truncation possible) |
| FortiGate KV | ✅ Yes | Very Low | ✅ Yes |
| Generic KV | ⚠️ Varies | Medium | ✅ Yes (mandatory) |
| Any KV behind syslog | ⚠️ MTU truncation | Medium | ✅ Yes |

---

## Pre-Extract Problematic KV Values — Nested JSON / Special Characters (concern #143)

> 📋 Lesson learned from FortiWeb KV parser. When a KV field's value contains nested JSON, unescaped quotes, base64 `==`, or XSS payloads, `parse_key_value()` will misparse or fail entirely — even if the value is quoted.

### Problem

Some vendors embed complex data inside KV values:

| Field Example | Content | Why it Breaks |
|--------------|---------|---------------|
| `bot_info="{\"is_bot\":true,...}"` | Nested JSON with unescaped `"` inside outer quotes | Parser sees inner `"` as closing quote |
| `http_url="/path?x=1&y=<script>alert('xss')</script>"` | XSS payload with `=`, quotes, `<>` | `=` inside value creates phantom keys |
| `payload="dGVzdA=="` | Base64 with trailing `==` | `==` looks like `key=value` boundary |

### Solution Pattern: Pre-Extract → Placeholder → Parse → Restore

```vrl
# 1. Pre-extract BEFORE parse_key_value
_extracted_url = ""
_extracted_bot_info = ""

# Regex anchored to NEXT known field boundary (non-greedy + lookahead to next key=)
_url_m, _url_e = parse_regex(_kv_body, r'http_url="(?P<url>.+?)" (?P<next>http_\w+=)')
if _url_e == null {
    _extracted_url = string!(_url_m.url)
    _kv_body = replace(_kv_body, r'http_url=".+?" (http_\w+=)', "http_url=\"_safe_\" $1")
}

_bot_m, _bot_e = parse_regex(_kv_body, r'bot_info="(?P<bot>\{.+\})" (?P<next>\w+=)')
if _bot_e == null {
    _extracted_bot_info = string!(_bot_m.bot)
    _kv_body = replace(_kv_body, r'bot_info="\{.+\}" (\w+=)', "bot_info=\"_safe_\" $1")
}

# 2. Now parse_key_value safely
kv, kv_err = parse_key_value(_kv_body, key_value_delimiter: "=", field_delimiter: " ")

# 3. After merge, restore extracted values
if _extracted_url != "" { .http_url = _extracted_url }
if _extracted_bot_info != "" { .bot_info = _extracted_bot_info }
```

### Key Rules

1. **Identify risky fields** during log analysis — any field with nested JSON, URLs with query params, encoded payloads, or free-text with `=`/`"`
2. **Regex must anchor to next field** — use `(?P<next>\w+=)` as boundary to avoid greedy over-matching
3. **Replace with short placeholder** like `"_safe_"` — keeps KV structure intact for remaining fields
4. **Restore AFTER merge** — assign extracted value back to correct field name
5. **Works for any KV parser** — not just FortiWeb; applies to FortiGate, generic syslog KV, etc.

### When to Apply

- KV field value contains `{...}` (nested JSON)
- KV field value contains base64 (trailing `==`)
- KV field value contains XSS/SQLi payloads (quotes, `=`, angle brackets)
- KV field value is known to be "free-text" with unpredictable content (e.g. `msg=`, `http_url=`)

### Edge Case: Last Field in Log Line

If the problematic field is the **last field** in the KV body, there is no `(?P<next>\w+=)` to anchor to. In that case, anchor to end-of-string instead:

```vrl
# Last-field variant: anchor to end-of-string
_m, _e = parse_regex(_kv_body, r'last_field="(?P<val>.+)"$')
if _e == null {
    _extracted_last = string!(_m.val)
    _kv_body = replace(_kv_body, r'last_field=".+"$', "last_field=\"_safe_\"")
}
```

**Rule**: always check if the target field can appear last. If yes, provide a secondary regex with `$` anchor as fallback.

### Reference Implementation

- `vrl-parsers/fortiweb/fortiweb-kv.vrl` lines 44-57 — pre-extracts `http_url` and `bot_info`
