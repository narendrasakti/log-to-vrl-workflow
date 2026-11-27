# VRL Parser Performance & Style Guide

> 📋 Reference untuk concerns #81-#86, #112-#118. Goals: parser ringan, simple, tidak verbose, minimal looping.

## 📑 Section Index

> Navigasi hemat token (detail: `.ai/token-optimization.md` Part B). **Jangan baca file penuh (~10K token)** — concern-indexed, grep `concern #N` atau `#N`, baca chunk-nya.

- New Parser Logic Guide — Allowed vs Conditional vs Forbidden
- #81 — Cache `string!()` coercion
- #82 — Cache `exists()` flag
- #83 — Accumulator pattern (whitelist build)
- #84 — Single-pass key normalization
- #85 — Prefer native `parse_*()` over manual regex
- #86 — Early `abort` for parse errors
- Audit Checklist (performance review)
- #112 — `compact(string: true)` replaces `map_values`+`compact()`
- #113 — Remove snake_case normalization
- #114 — Inline static `for_each` arrays
- #115 — Regex DFA for multi-pattern matching
- #116 — Skip `map_values` boolean conversion (non-JSON parsers)
- #117 — `parse_key_value` replaces multiple `parse_regex`
- #118 — Combine multiple `map_values(recursive)` into single pass
- #142 — KV phantom boolean prevention
- Cross-References

Vector & VRL adalah Rust-based — execution sangat cepat. Tapi parser dengan **ratusan ribu events/detik** (firewall traffic) tetap butuh diperhatikan: tiap micro-overhead terakumulasi besar di production.

**13 items** yang impact paling besar:

| # | Item | Concern | Impact |
|---|------|---------|--------|
| 1 | Cache `string!()` coercion | #81 | 🔴 HIGH |
| 2 | Cache `exists()` flag | #82 | 🟡 MED |
| 3 | Accumulator pattern (whitelist) | #83 | 🔴 HIGH |
| 4 | Single-pass key normalization | #84 | 🟡 MED |
| 5 | Prefer native `parse_*()` | #85 | 🟡 MED |
| 6 | Early `abort` for parse errors | #86 | 🔴 HIGH |
| 7 | `compact(string: true)` replaces map_values+compact | #112 | 🔴 HIGH |
| 8 | Remove snake_case normalization | #113 | 🔴 CRITICAL |
| 9 | Inline static for_each arrays | #114 | 🟡 MED |
| 10 | Regex DFA for multi-pattern matching | #115 | 🟢 LOW |
| 11 | Skip boolean conversion for non-JSON parsers | #116 | 🔴 HIGH |
| 12 | `parse_key_value` replaces multiple `parse_regex` | #117 | 🟡 MED |
| 13 | Combine multiple `map_values` into single pass | #118 | 🟡 MED |

> **Proven results**: Check Point pilot — 3058m → 480m CPU (**84% reduction**), 330Mi → 107Mi RAM (**68% reduction**) by applying #112-#115.

---

## 🎯 New Parser Logic Guide — Allowed vs Conditional vs Forbidden

> ⭐ **WAJIB BACA** sebelum generate parser baru. Panduan ini menentukan operasi VRL mana yang boleh dipakai default, mana yang hanya boleh di kondisi tertentu, dan mana yang dilarang.

### ✅ ALWAYS ALLOWED (ringan, pakai langsung)

| Operation | Contoh | Cost |
|-----------|--------|------|
| `if exists()` + direct assign | `if exists(.src) { .source.ip = .src }` | ~0 (hash lookup) |
| `del()` explicit per field | `del(.deviceDirection)` | ~0 (hash remove) |
| `string!()`, `to_int!()` coercion | `_port = to_int!(.dpt)` | ~0 (type cast) |
| `split()`, `contains()`, `starts_with()` | `split(_msg, " ", limit: 2)` | ~0 (string op) |
| `replace()` single call | `replace(_ts, " GMT", " +0000")` | ~0 (1 regex) |
| `includes()` for multi-value check | `if includes(["tcp","udp","icmp"], _proto)` | ~0 (array scan) |
| `parse_cef` / `parse_json` / `parse_key_value` / `parse_syslog` / `parse_csv` | 1 call per parser | Native Rust |
| `parse_timestamp()` per timestamp field | 1 call per unique timestamp | Native Rust |
| `compact(., recursive: true, string: true)` | 1 call at Section 4 | 1 tree walk |
| `format_timestamp!()` | 1 call for office hours | ~0 |
| `is_ipv4()` / `is_ipv6()` validation | IP sanitize block | ~0 |
| `downcase()` for internal matching | `_lower = downcase(_raw)` for if/else | ~0 |

### ⚠️ CONDITIONAL (hanya jika kondisi terpenuhi)

| Operation | Kapan BOLEH | Kapan TIDAK BOLEH | Concern |
|-----------|-------------|-------------------|---------|
| **`map_values(recursive: true)`** bool→string | Parser pakai `parse_json()` | Parser CEF/syslog/CSV (ga produce boolean) | #116 |
| **`map_values(.)`** bool→null (non-recursive) | KV parsers — phantom boolean prevention | Non-KV parsers (CEF/syslog/CSV/JSON) | #142 |
| **`map_values(recursive: true)`** empty→null | Kalau ga pakai `compact(string: true)` | Kalau sudah pakai `compact(string: true)` | #112 |
| **`for_each()`** | Array **dynamic** (runtime, unknown length) — e.g. JSON arrays, `keys()` iteration | Array **static** (known at write-time) — inline instead | #114 |
| **`map_keys()`** | Snake_case normalization masih dipakai (Option B) | Kalau sudah remove normalization (Option A) | #113 |
| **`parse_regex()`** | Format yang **ga ada** native parser, atau extract specific pattern dari free-text | Format yang ADA native parser (`parse_key_value`, `parse_syslog`, `parse_cef`) | #85, #117 |
| **`get_enrichment_table_record()` GeoIP** | Low/medium volume + `geoip_table` loaded + field needed | High-volume traffic/firewall logs; leave commented by default | GeoIP |
| **Multiple `replace()`** on same string | CEF empty value quoting (3-pass, concern #70/#75) | Non-CEF format atau single replacement | #75 |
| **`match()` regex DFA** | ≥6 patterns di 1 branch (routing/filtering) | ≤5 patterns (pakai `contains()` aja) | #115 |
| **`for_each(keys(.))`** dynamic | Key cleanup yang **harus** iterate unknown keys | Key deletion yang fields-nya **sudah diketahui** | #114A |

### 🚫 FORBIDDEN (selalu hindari — ada alternatif yang lebih ringan)

| Operation | Kenapa Dilarang | Alternatif | Concern |
|-----------|----------------|------------|---------|
| `for_each` over **static** array | Loop overhead untuk data yang sudah diketahui | Inline `if exists()` / `del()` per field | #114 |
| `for_each(keys(.))` untuk device\* delete | Iterasi SEMUA root keys padahal target sudah known | Explicit `del(.deviceDirection)` etc. | #114A |
| Inner `for_each` untuk skip-list check | Nested loop O(N×M) | `includes([...], key)` — single call | #114B |
| `map_values` bool conversion di non-JSON | Full tree walk yang convert ZERO booleans | Skip entirely (comment saja) | #116 |
| Multiple `parse_regex` on same string (KV data) | N regex compilations untuk N keys | 1× `parse_key_value()` | #117 |
| 2+ separate `map_values(recursive)` passes | Multiple full tree walks | Combine into 1 pass | #118 |
| `string!()` same field ≥2× tanpa cache | Repeated type check + allocation | Cache: `_val = string!(.field)` | #81 |
| `downcase()` pada field **values** di output | Mengubah raw vendor data (concern #87) | Hanya untuk internal matching/routing | #64, #87 |

### 📊 Decision Flowchart — Per Operasi

```
BUTUH extract key=value dari string?
├── Ada ≥3 pairs dgn delimiter konsisten? → parse_key_value() [#117]
├── Hanya 1-2 fields? → parse_regex() OK
└── Format custom/irregular? → parse_regex() OK

BUTUH loop over fields/keys?
├── Array STATIC (known at compile)? → INLINE, jangan for_each [#114]
├── Array DYNAMIC (runtime length)?
│   ├── Ada inner loop untuk skip-list? → includes() [#114B]
│   └── Pure dynamic iteration → for_each() OK
└── Keys deletion (device*, vendor prefix)?
    ├── Fields KNOWN dari spec? → explicit del() [#114A]
    └── Fields UNKNOWN (user-defined)? → for_each(keys(.)) OK

BUTUH convert booleans → strings?
├── Parser pakai parse_json()? → map_values() KEEP [#116]
│   └── Juga butuh empty→null? → COMBINE jadi 1 pass [#118]
├── Parser KV (parse_key_value)? → map_values() bool→NULL (non-recursive) [#142]
└── Parser CEF/syslog/CSV? → SKIP map_values [#116]

BUTUH cleanup empty strings?
├── Null = KONTRAK SKEMA? → map_values empty→null ONLY, SKIP compact [#89/#90]
│   Ciri: field fixed per vendor spec, di-query downstream (dashboard/detection),
│   atau parser sengaja menyelamatkannya (quote trailing empty key= [#89]).
│   Menghapusnya = dokumen hilang dari query. Contoh: trendmicro-email-security-cef.
└── Null = ARTEFAK MERGE? → compact(string: true) [#112]
    Ciri: berasal dari `. = merge(., parsed)` payload vendor mentah, schema varies
    per event, tidak ada konsumen downstream. Raw tetap aman di .event.original.
    Contoh: cyble-json.

BUTUH string matching ≥6 patterns?
├── Same prefix? → match() dengan grouped regex [#115]
└── ≤5 patterns? → contains() / includes() OK
```

### 🏋️ Heaviness Budget per Parser

Target: parser score ≤ 150 (heuristic). Score formula:

```
score = (regex × 15) + (parse_calls × 10) + (for_each × 8) + (replace × 5) + (split × 3) + (compact × 10) + (map_kv × 8)
```

| Score Range | Rating | Action |
|-------------|--------|--------|
| 0-100 | 🟢 Light | No action needed |
| 101-200 | 🟡 Medium | Review — acceptable jika necessary complexity |
| 201-300 | 🔴 Heavy | Audit required — cari operations yang bisa di-optimize |
| 300+ | 🔴🔴 Very Heavy | WAJIB optimize sebelum deploy |

### ⏱️ Runtime Duration Tiers (transform-only, per event)

Use the measurement contract in [Step 8](../workflows/log-to-vrl.md#-step-8-performance-check--optimize-loop); functional harness wall time is not a transform measurement.

⚠️ **Tier-aware threshold** — bukan apple-to-apple per parser. Multi-event-type dispatcher punya inherent overhead untuk format detection + branch routing. Contextualize sebelum panic.

| Parser Tier | Description | Target | Acceptable | Action if exceeded |
|-------------|-------------|--------|------------|--------------------|
| **Tier A: Single-type simple** | One format, one event type, no nested loops | ≤ 60ms | ≤ 80ms | Audit if > 80ms |
| **Tier B: Single-type with normalization** | One event type but does deep object/array normalization for ES safety | ≤ 100ms | ≤ 150ms | Optimize loops if > 150ms |
| **Tier C: Multi-type dispatcher** | 3+ event types in one file, branch routing via `_event_type` | ≤ 200ms | ≤ 300ms | Consider splitting if > 300ms |
| **Tier D: Heavy multi-format adapter** | Multi-format (CEF+KV) + multi-type + variant headers | ≤ 300ms | ≤ 400ms | Required: split file or simplify |

**Examples** (measured 2026-05-27):
- `cloudflare-json.vrl` (Tier A): ~66ms ✅ — single type, flat HTTP fields
- `trendmicro-vision-one-json.vrl` (Tier C): ~250ms ✅ — 4 event types, deep normalization for filters/detail/eppAgent

**Important**: ~250-260ms includes Vector CLI startup overhead (~200ms baseline). Actual VRL execution time is much shorter. Don't panic if `test-vrl.sh` shows 250ms for complex parsers — production Vector daemon has zero startup overhead per event.

### Cross-reference

- Concern #8.2 — original 80ms target (assumed single-type baseline)
- Tier classification helps explain why heavy multi-type parsers (e.g. checkpoint with 7+ blades) naturally exceed 80ms without being "broken"

### Quick Check Command

```bash
# Score semua parsers, sorted heaviest first
for f in vrl-parsers/*/*.vrl; do
  fname=$(basename "$f")
  regex=$(grep -c 'parse_regex\|match(' "$f" 2>/dev/null)
  parse=$(grep -c 'parse_cef\|parse_json\|parse_kv\|parse_csv\|parse_syslog\|parse_timestamp\|parse_key_value' "$f" 2>/dev/null)
  fe=$(grep -c 'for_each(' "$f" 2>/dev/null)
  repl=$(grep -c 'replace(' "$f" 2>/dev/null)
  spl=$(grep -c 'split(' "$f" 2>/dev/null)
  comp=$(grep -c 'compact(' "$f" 2>/dev/null)
  mkv=$(grep -c 'map_keys\|map_values' "$f" 2>/dev/null)
  score=$(( regex*15 + parse*10 + fe*8 + repl*5 + spl*3 + comp*10 + mkv*8 ))
  printf "%-4d %s\n" $score "$fname"
done | sort -rn | head -15
```

---

## ⚡ #81 — Cache `string!()` Coercion

**Problem**: `string!()` adalah type coercion + abort fallible — tiap call = type check + potentially allocation. Field yang sama di-coerce 4-5x = wasted CPU.

**Hotspots discovered**:
- `fortigate-cef+kv.vrl`: 110× `string!()` calls
- `paloalto-cef.vrl`: 93× calls
- `fortiweb-cef.vrl`: 81× calls

### ❌ Slow Pattern

```vrl
.source.user.name = string!(.duser)
.user.name = string!(.duser)
.user.full_name = string!(.duser)
.event.action_user = string!(.duser)
del(.duser)
```

### ✅ Fast Pattern

```vrl
_duser = string!(.duser)
.source.user.name = _duser
.user.name = _duser
.user.full_name = _duser
.event.action_user = _duser
del(.duser)
```

**Rule of thumb**: Field di-coerce ≥2 kali → cache di local var. Naming convention: `_<field_name>` atau `_<purpose>`.

### Special Case: Conditional Mapping

```vrl
# ❌ Slow + repetitive
if exists(.cat) { .rule.category = string!(.cat) }
if exists(.cat) { .threat.tactic.name = string!(.cat) }
if exists(.cat) { .category = string!(.cat) }

# ✅ Cache + flag
if exists(.cat) {
    _cat = string!(.cat)
    .rule.category = _cat
    .threat.tactic.name = _cat
    .category = _cat
    del(.cat)
}
```

---

## ⚡ #82 — Cache `exists()` Flag

**Problem**: `exists(.field)` di VRL = O(1) hash lookup, tapi tetep ada overhead per-call. Repeated check untuk field yang sama dalam scope yang sama = wasted.

**Hotspots**:
- `fortigate-cef+kv.vrl`: 113× `if exists()` chains
- `fortiweb-cef.vrl`: 78× chains

### ❌ Slow Pattern

```vrl
if exists(.duser) && !is_nullish(.duser) { ... }
# 50 lines later
if exists(.duser) && string!(.duser) != "" { ... }
# 30 more lines
if exists(.duser) { .user.name = string!(.duser) }
```

### ✅ Fast Pattern

```vrl
_has_duser = exists(.duser) && !is_nullish(.duser)
_duser = ""
if _has_duser { _duser = string!(.duser) }

# Use flag + cached value throughout
if _has_duser { ... }
if _has_duser && _duser != "admin" { ... }
if _has_duser { .user.name = _duser }
```

**Rule of thumb**: Field di-`exists()` ≥3× → cache flag. Bonus: kombinasi dengan #81 (cache string).

### Anti-pattern: Don't Pre-check Everything

JANGAN bikin flag untuk SETIAP field — kalau hanya 1-2 check, langsung pakai `exists()`. Cache hanya untuk field yang HEAVILY referenced (≥3×).

---

## ⚡ #83 — Accumulator Pattern (Whitelist Build)

**Problem**: Parser yang buang banyak field via `del()` (firewall, EDR) jadi verbose dan slow. `paloalto-cef.vrl` punya **110 `del()` calls**. Tiap `del()` = hash entry removal.

**Better approach** (dari `dsiem-plugin_fortisiem.yaml`): build whitelist accumulator, replace root sekali di akhir.

### ❌ Verbose Pattern (banyak del)

```vrl
# ECS mapping done...
del(.PanOSEventID)
del(.PanOSStage)
del(.PanOSPublicIPv4)
del(.PanOSPrivateIPv4)
del(.PanOSEndpointSN)
del(.PanOSGlobalProtectClientVersion)
# ... 100 more dels
```

### ✅ Accumulator Pattern

```vrl
# Build keepers in local var
_keep = {}
_keep.timestamp = .timestamp
_keep."@timestamp" = ."@timestamp"
_keep.event = .event
_keep.source = .source
_keep.destination = .destination
_keep.user = .user
_keep.observer = .observer
_keep.rule = .rule
_keep.host = .host
_keep.network = .network
_keep.type = .type
_keep.subtype = .subtype
_keep.index_name = .index_name
_keep.office_hours_status = .office_hours_status
# ... vendor-specific fields yang mau di-keep

# Replace root in single op
. = _keep
```

### Trade-offs

| Aspect | `del()` per field | Accumulator |
|--------|-------------------|-------------|
| Code length | 100+ lines | ~30 lines |
| Maintenance | Tambah field baru → tambah 1 del() | Tambah field baru → tambah 1 _keep assignment |
| Risk | Lupa del() = pollution | Lupa _keep = data loss |
| Performance | 100 hash deletes | 1 root replace |
| Flexibility | Easy to skip del kalau perlu | Harus eksplisit di whitelist |

### When to Use

✅ **Use accumulator** untuk:
- Parser dengan ≥30 fields untuk delete (firewall, EDR)
- Vendor yang kirim banyak metadata yang gak relevan
- High-volume sources (traffic logs)

❌ **Stick with del()** untuk:
- Parser dengan ≤10 fields untuk delete
- Vendor yang fields-nya sebagian besar useful
- Low-volume sources (audit logs)

### Hybrid Approach

Untuk parser kompleks dengan multiple log types, bisa per-type accumulator:

```vrl
if _log_type == "traffic" {
    _keep = {}
    _keep.source = .source; _keep.destination = .destination
    _keep.network = .network
    # ... traffic-specific
    . = _keep
} else if _log_type == "threat" {
    _keep = {}
    _keep.threat = .threat; _keep.rule = .rule
    # ... threat-specific
    . = _keep
}
```

---

## ⚡ #84 — Single-Pass Key Normalization

**Problem**: Multiple `for_each(keys(.))` loops untuk operations berbeda = scan keys multiple times. `sentinelone-json.vrl` punya **19 loops**, `socradar-json.vrl` 14.

### ❌ Multiple Iterations

```vrl
# Iteration 1: snake_case
for_each(keys(.)) -> |_, k| {
    _ks = to_string(k)
    _snake = downcase(replace(_ks, r'[^a-z0-9]+', "_"))
    if _snake != _ks { . = set!(., [_snake], get!(., [_ks])); . = remove!(., [_ks]) }
}

# Iteration 2: strip vendor prefix
for_each(keys(.)) -> |_, k| {
    _ks = to_string(k)
    if starts_with(_ks, "panos_") {
        _stripped = replace(_ks, "panos_", "")
        . = set!(., [_stripped], get!(., [_ks])); . = remove!(., [_ks])
    }
}

# Iteration 3: flatten nested
for_each(keys(.)) -> |_, k| {
    _ks = to_string(k)
    _val = get!(., [_ks])
    if is_object(_val) { ... flatten ... }
}
```

### ✅ Single-Pass Combined

```vrl
for_each(keys(.)) -> |_, k| {
    _ks = to_string(k)
    if !starts_with(_ks, "@") {
        _val = get!(., [_ks])

        if is_object(_val) {
            # Flatten nested object
            _sub = object!(_val)
            for_each(keys(_sub)) -> |_, sk| {
                _sks = to_string(sk)
                _sv = get!(_sub, [_sks])
                _new_key = downcase(replace(_ks + "_" + _sks, r'[^a-z0-9]+', "_"))
                . = set!(., [_new_key], _sv)
            }
            . = remove!(., [_ks])
        } else {
            # Snake_case + strip prefix in one shot
            _stripped = _ks
            if starts_with(_ks, "panos_") { _stripped = replace(_ks, "panos_", "") }
            _snake = downcase(replace(_stripped, r'[^a-z0-9]+', "_"))
            _snake = replace(_snake, r'^_|_$', "")
            if _snake != _ks && _snake != "" {
                . = set!(., [_snake], _val)
                . = remove!(., [_ks])
            }
        }
    }
}
```

### Caveat: When Multiple Loops are OK

Multiple loops fine kalau:
- **State changes between loops** — e.g. flatten dulu, baru normalize hasil flatten
- **Different scope** — loop pertama iterate `.threat_indicators`, loop kedua iterate root

Yang BURUK: 3 loops yang semuanya iterate root keys dengan filter berbeda.

### Idiomatic Alternatives

```vrl
# Bulk rename via map_keys (concern #37) — fastest for simple ops
. = map_keys(.) -> |k| { downcase(string!(k)) }

# Bulk filter via filter() — fastest for removal
. = object!(filter(.) -> |k, _| { !starts_with(string!(k), "_internal") })
```

`map_keys()` dan `filter()` lebih cepat dari manual `for_each` karena Rust-optimized.

---

## ⚡ #85 — Prefer Native `parse_*()` Over Manual Regex

**Problem**: `parse_regex()` kompleks lebih lambat dari built-in `parse_syslog`/`parse_cef`/`parse_key_value` yang Rust-native.

### Replacements

| Pattern | Slow Manual | Fast Native |
|---------|-------------|-------------|
| Syslog header | `parse_regex(msg, r'^<(?P<pri>\d+)>(?P<ts>...)\s+(?P<host>\S+)...')` | `parse_syslog(msg)` |
| Key-value pairs | `for_each split → split "=" limit 2` | `parse_key_value(msg, key_value_delimiter: "=", field_delimiter: " ")` |
| CEF format | `parse_regex(msg, r'^CEF:\d+\|...')` | `parse_cef(msg, translate_custom_fields: true)` |
| URL-encoded | Manual `replace` chains | `parse_url(.url)` |
| User agent | Manual regex | `parse_user_agent(.ua)` |
| JSON | `parse_regex` for fields | `parse_json(msg)` then access |

### When Manual Regex IS Justified

✅ Acceptable use:
- Format yang **memang gak ada** native parser (custom vendor format)
- Need **specific extraction** dari sebagian message (e.g. extract IP dari free-text MSG)
- Pre-processing **sebelum** native parser (e.g. fix corrupted CEF)

❌ Avoid kalau:
- Native parser available untuk format yang sama
- Cuma performance-naïve assumption "regex lebih flexible"

### Example: Aruba Syslog (Free-form)

```vrl
# Section 2: Native parse first
parsed, err = parse_syslog(original_msg)

if err == null {
    _msg = string!(parsed.message)

    # Section 2c: Extract structured fields from MSG body via regex (justified)
    # because Aruba puts IP in free text after parse_syslog already extracted header
    _ip_match, _ie = parse_regex(_msg, r'(?P<ip>\d+\.\d+\.\d+\.\d+)')
    if _ie == null { .source.ip = string!(_ip_match.ip) }
}
```

---

## ⚡ #86 — Early `abort` for Parse Errors

**Problem**: Saat parse fail, parser tetep lanjut Section 3-9 (ECS mapping, defaults, cleanup) untuk event yang udah pasti gagal. Wasted CPU.

### ❌ Wasteful Pattern

```vrl
# Section 2
if err != null {
    .parse_error = "..."
    .index_name = "failed-parse"
}

# Section 3-9 tetap jalan (waste)
if _parse_ok {
    # ECS mapping
}
# Defaults, cleanup, timestamp, office hours — semua masih run
```

### ✅ Early Bail

```vrl
# Section 2 — header syslog (2b) HARUS sudah di-extract sebelum blok ini
if err != null {
    # Mandatory fields dulu (ECS-STANDARD § Mandatory Output Fields) — baru abort
    .parser_version = _parser_version
    .parsed_status  = "failure"
    .parse_error    = "..."
    .event.original = original_msg
    .index_name     = "failed-parse"
    ."@timestamp"   = now()
    # .syslog_timestamp/.syslog_ip/.syslog_hostname sudah terisi dari 2b
    if is_timestamp(.syslog_timestamp) {
        .timestamp = .syslog_timestamp
    } else {
        .timestamp = now()
    }
    abort   # ← skip Section 3-9, pipeline routes to failed-parse index
}

# Section 3-9 cuma jalan untuk valid parses
# ECS mapping, defaults, etc.
```

⚠️ **Jangan abort dengan event telanjang.** Yang boleh dilewati `abort` cuma
*enrichment* (ECS mapping, geo, office_hours) — **bukan** identitas event.
Tanpa `.parser_version` / `.parsed_status` / `.syslog_*` / `.timestamp`, index
`failed-parse` tanpa `parser_name` cuma bilang "ada yang gagal" tanpa bisa dijawab "dari mana, versi
mana, kapan" — padahal justru saat gagal metadata itu yang paling dibutuhkan.
Biayanya ~4 assignment, dan hanya di jalur event yang gagal.

### Pipeline Setup Required

Vector transform config harus include:
```yaml
transform_vendor:
  type: remap
  drop_on_abort: false   # ← preserve event di failed-parse index
  drop_on_error: true
```

⚠️ **CRITICAL**: `drop_on_abort: false` berarti event yang `abort` TETAP forwarded ke sink dengan partial state. Pipeline filter/route by `.index_name` ke `failed-parse` index.

### Trade-off: Visibility

| Approach | Pro | Con |
|----------|-----|-----|
| Early `abort` | Faster, less waste | Failed events miss Section 3-9 enrichment (defaults, observer.ip extraction, etc.). **Mandatory fields tetap WAJIB di-set sebelum `abort`** — bukan bagian yang boleh dikorbankan |
| Lanjut process | More complete failed-parse output | Slower, more CPU |

### Recommendation

✅ **Use early abort** untuk:
- High-volume parsers (firewall traffic): performance critical
- Format yang udah hopeless kalau parse fail (not fragmented)

❌ **Lanjut process** untuk:
- Low-volume parsers (audit, EDR): completeness matters
- Format yang punya recovery patterns (concern #32 fragment, #34 truncated CEF) — partial parse possible

### Hybrid (Best of Both)

```vrl
# Section 2: Try multiple recovery patterns first
if err != null {
    # Try fragment recovery (concern #32)
    # Try truncation repair (concern #34)
    # Try lenient fallback (concern #75)
}

# Final check: jika semua recovery gagal, abort
if exists(.parse_error) && !exists(.is_fragment) && !exists(.is_truncated) {
    .parser_version = _parser_version
    .parsed_status  = "failure"
    .index_name     = "failed-parse"
    ."@timestamp"   = now()
    if is_timestamp(.syslog_timestamp) {
        .timestamp = .syslog_timestamp
    } else {
        .timestamp = now()
    }
    abort
}
```

---

## Audit Checklist (Performance Review)

Setelah selesai bikin parser, jalankan checklist:

- [ ] **#81**: Field di-coerce `string!()` ≥2× → cached?
- [ ] **#82**: Field di-`exists()` ≥3× → cached flag?
- [ ] **#83**: Total `del()` calls ≥30 → consider accumulator pattern?
- [ ] **#84**: Multiple `for_each(keys(.))` di scope yang sama → bisa di-merge?
- [ ] **#85**: Pakai `parse_regex` untuk format yang punya native parser?
- [ ] **#114A**: `for_each(keys(.))` filtering device\* → explicit `del()` chain?
- [ ] **#114B**: Inner `for_each` over static skip-list → `includes()` call?
- [ ] **#114C**: `for_each` over known cs/cn fields → explicit `if exists` per field?
- [ ] **#86**: Section 3-9 jalan untuk failed events? Should `abort` early?
- [ ] **#116**: Parser non-JSON punya `map_values` bool conversion? → remove!
- [ ] **#117**: Multiple `parse_regex` on same string for key=value extraction? → `parse_key_value`
- [ ] **#118**: Multiple `map_values(recursive)` calls? → combine into 1 pass
- [ ] **GeoIP**: `get_enrichment_table_record()` disabled/commented for high-volume traffic? `geoip_table` loaded if enabled?

### Quick Audit Command

```bash
# Count hotspots di parser
for f in vrl-parsers/*/*.vrl; do
  s=$(grep -c "string!(" "$f")
  e=$(grep -c "if exists(" "$f")
  d=$(grep -c "^[[:space:]]*del(" "$f")
  l=$(grep -c "for_each" "$f")
  printf "%-50s string!:%-3d exists:%-3d del:%-3d loops:%-2d\n" "$(basename $f)" $s $e $d $l
done | sort -k2 -t: -nr | head -10
```

---

## ⚡ #112 — `compact(string: true)` Replaces `map_values` + `compact()`

**Problem**: Standard pattern uses 2 recursive tree walks:
1. `map_values(., recursive: true)` — convert `""` → `null`
2. `compact(., recursive: true)` — remove nulls

**Discovery**: VRL `compact()` has `string` parameter (default `false`). With `string: true`, empty strings are removed directly — no intermediate `null` conversion needed.

### ❌ Old Pattern (2 recursive walks)

```vrl
# Walk 1: convert "" → null
. = map_values(., recursive: true) -> |value| {
    if is_string(value) { _s = string!(value); if _s == "" { null } else { value } } else { value }
}
# Walk 2: remove nulls
. = compact(., recursive: true)
```

### ✅ New Pattern (1 native call)

```vrl
. = compact(., recursive: true, string: true)
```

**Impact**: ~15% CPU reduction (measured on Check Point). `compact()` is native Rust — single pass over entire event tree.

### Caveats

- **Boolean producers**: If parser format produces actual booleans (rare in CEF/KV, common in JSON), the `map_values` bool→string conversion is still needed as a separate step. BUT: check if your parser actually produces booleans first — most CEF/KV parsers don't.
- **Concern #59/#89 (null preservation)**: `compact(string: true)` removes empty strings AND nulls. If specific fields MUST be null (not absent), skip `compact()` and use `map_values` only (concern #90).
- **Concern #68 revised**: Concern #68 pattern (`map_values` empty→null + compact) can now be simplified to just `compact(string: true)` for parsers without null-preservation needs.

---

## ⚡ #113 — Remove Snake_case Normalization

**Problem**: Snake_case `for_each(keys(.))` loop is the **single heaviest CPU operation** across all parsers:
- Per key: `downcase()` + 2× `replace(regex)` + `get!()` + `set!()` + `remove!()`
- ~6 ops × 30-50 keys = **180-300 ops/event**
- Measured: **70% of total parser CPU** on Check Point (~1,800m of 3,058m)

### Option A: Remove entirely (AGGRESSIVE — max performance)

```vrl
# BEFORE: heavy snake_case loop
_all_keys = keys(.)
for_each(_all_keys) -> |_i, _k| {
    _ks = to_string(_k)
    if !starts_with(_ks, "@") {
        _camel = replace(_ks, r'([a-z0-9])([A-Z])', "${1}_${2}")
        _snake = replace(downcase(_camel), r'[^a-z0-9]+', "_")
        _snake = replace(_snake, r'^_|_$', "")
        if _snake != _ks && _snake != "" {
            . = set!(., [_snake], get!(., [_ks]))
            . = remove!(., [_ks])
        }
    }
}

# AFTER: nothing — fields stay as raw vendor names
# Index template updated with aliases for backward compatibility
```

**Requires**: Update `index-template-{vendor}.json` with alias mappings:
```json
"logUid": { "type": "keyword" },
"log_uid": { "type": "alias", "path": "logUid" }
```

### Option B: Use `map_keys()` (CONSERVATIVE — moderate gain)

```vrl
# BEFORE: manual for_each loop
for_each(keys(.)) -> |_, _k| { ... downcase + replace ... }

# AFTER: Rust-optimized map_keys (concern #37)
. = map_keys(.) -> |k| {
    _ks = string!(k)
    if starts_with(_ks, "@") || contains(_ks, ".") { _ks
    } else {
        _camel = replace(_ks, r'([a-z0-9])([A-Z])', "${1}_${2}")
        _snake = replace(downcase(_camel), r'[^a-z0-9]+', "_")
        replace(_snake, r'^_|_$', "")
    }
}
```

### Decision Matrix

| Factor | Option A (remove) | Option B (map_keys) |
|--------|-------------------|---------------------|
| CPU savings | ~70% | ~20-30% |
| Breaking changes | Yes (field names change) | No |
| Index template work | Alias migration needed | None |
| Dashboard impact | Mitigated by aliases | None |
| Recommended for | High-volume, willing to migrate | Conservative, backward-compat |

### Measured Impact (Check Point)

| Metric | With snake_case | Without (Option A) |
|--------|----------------|-------------------|
| CPU | 3058m | 480m |
| RAM | 330Mi | 107Mi |
| Ops/event | ~600-800 | ~100-200 |

---

## ⚡ #114 — Inline Static `for_each` Arrays

**Problem**: Concern #92 (declarative array+loop) and #93 (dynamic delete array) are **readable patterns** but carry loop overhead for fixed-size operations.

### Cost of Array+Loop vs Inline

```vrl
# Array+loop (concern #92): 1 array alloc + N iterations + N get/set
_string_maps = [["src", "source.ip"], ["dst", "destination.ip"], ...]
for_each(_string_maps) -> |_, m| {
    _pair = array(m)
    _raw = string!(_pair[0]); _ecs = string!(_pair[1])
    _v, _e = get(., [_raw])
    if _e == null && !is_null(_v) { . = set!(., split(_ecs, "."), _v) }
}

# Inline: direct field access, zero overhead
if exists(.src) { .source.ip = .src }
if exists(.dst) { .destination.ip = .dst }
```

### When to Inline (concern #114)

- **Array size fixed** (known at write-time, not dynamic)
- **High-volume parser** (firewall traffic — every micro-op matters)
- **Simple mapping** (1:1 raw→ECS, no transformation per element)

### When to Keep Array+Loop (#92/#93)

- **Dynamic arrays** (runtime-computed, e.g. csN segments in Check Point)
- **Low-volume parser** (audit logs — readability >> performance)
- **Frequently changing mappings** (array easier to maintain)
- **Complex per-element logic** (type conversion, conditional, etc.)

### Applied Patterns (2026-05-06 audit)

**Pattern A: device\* key sweep → explicit `del()`**

CEF parsers had `for_each(keys(.))` filtering keys starting with "device" for deletion. Since CEF device\* fields are fixed (deviceCustom*, deviceDirection, etc.), replace with explicit `del()` chain:

```vrl
# ❌ Dynamic sweep (iterates ALL root keys every event)
for_each(keys(.)) -> |_, k| {
    _ks = to_string(k)
    if starts_with(_ks, "device") { . = remove!(., [_ks]) }
}

# ✅ Explicit del (8 known CEF device* fields, zero iteration)
del(.deviceCustomDate1); del(.deviceCustomDate1Label)
del(.deviceCustomDate2); del(.deviceCustomDate2Label)
del(.deviceDirection); del(.deviceDnsDomain)
del(.deviceExternalId); del(.deviceFacility)
# ... etc — all known from CEF spec
```

Applied: 8 CEF parsers (f5, fortigate, paloalto, fortianalyzer, fortisandbox, fortiweb, forcepoint, easynac).

**Pattern B: Inner skip-list `for_each` → `includes()`**

Dynamic key iteration with inner static skip-list check can replace the inner loop with `includes()`:

```vrl
# ❌ Nested for_each for static skip-list
for_each(keys(._target)) -> |_, _tk| {
    _skip = false
    for_each(_ecs_tgt_skip) -> |_, s| { if _tk == to_string(s) { _skip = true } }
    if !_skip { ... }
}

# ✅ includes() — single call, no inner loop
for_each(keys(._target)) -> |_, _tk| {
    if !includes(["event", "source", "destination", "observer", "host", "user"], to_string(_tk)) {
        ...
    }
}
```

Applied: fortisiem (2 inner loops), sentinelone (1 inner loop).

**Pattern C: CEF cs/cn label loop → explicit `if exists` blocks**

FortiWeb had `for_each` over 9 cs/cn fields with dynamic label→snake_case conversion. Since fields are known (cs1-cs6, cn1-cn3), inline each:

```vrl
# ❌ Loop with dynamic label normalization
for_each(["cs1","cs2","cs3",...]) -> |_, _cf| {
    _lbl = get(., [_cf + "Label"]) ?? null
    _val = get(., [_cf]) ?? null
    if _val != null && _lbl != null {
        _fld = replace(downcase(to_string!(_lbl)), r'[^a-z0-9]+', "_")
        . = set!(., [_fld], _val)
    }
}

# ✅ Explicit per-field (known labels, zero iteration)
if exists(.cs1) && exists(.cs1Label) { _fld = replace(replace(downcase(string(.cs1Label) ?? ""), r'[^a-z0-9]+', "_"), r'^_|_$', ""); if _fld != "" { . = set!(., [_fld], .cs1) } }
# ... repeat for cs2-cs6, cn1-cn3
```

Applied: fortiweb-cef.vrl (9 cs/cn fields + 20 attack_str fields inlined).

### Measured Savings

~10% CPU on Check Point (minor compared to #113, but adds up with #112).

---

## ⚡ #115 — Regex DFA for Multi-Pattern Matching

**Problem**: Index routing with 6+ `contains()` calls evaluates each sequentially. VRL regex with alternation (`|`) compiles to **DFA** — single pass.

### ❌ Sequential Contains (25+ calls)

```vrl
if contains(_pk, "smartconsole") || contains(_pk, "smartview") ||
   contains(_pk, "smartdashboard") || contains(_pk, "smartreporter") ||
   contains(_pk, "smartlog") || contains(_pk, "smartevent") || ... {
    _idx = "checkpoint-system"
}
```

### ✅ Single Regex DFA (1 pass)

```vrl
if match(_pk, r'smart(console|view|dashboard|reporter|log|event|update|provisioning|workflow)|smart 1|system monitor|monitoring|...') {
    _idx = "checkpoint-system"
}
```

### Performance Characteristics

| # Patterns | `contains()` | `match()` regex | Winner |
|------------|--------------|-----------------|--------|
| 1-3 | ~3 calls | 1 regex compile+match | contains() |
| 4-5 | ~5 calls | 1 regex | ~tie |
| 6-10 | ~10 calls | 1 regex DFA | regex |
| 10+ | ~25 calls | 1 regex DFA | **regex (clear winner)** |

### Tips

- **Prefix sharing**: `smart(console|view|dashboard)` instead of `smartconsole|smartview|smartdashboard`
- **Subsumption**: `anti ?virus` matches both "antivirus" and "anti virus"
- **DFA size**: keep patterns < 100 alternations (beyond that, DFA compilation may be slow on first call)

### Measured Savings

~3% CPU — minor individually, but compounding with other optimizations.

---

## ⚡ #116 — Skip `map_values` Boolean Conversion for Non-JSON Parsers

**Problem**: All 34 parsers had `map_values(., recursive: true)` to convert booleans to strings (`true` → `"true"`). But **only `parse_json()` produces boolean values**. CEF/KV/syslog/CSV parsers output **strings only** — the `map_values` loop walks the entire event tree for zero conversions.

### Parse function output types

| Function | Produces booleans? | map_values needed? |
|----------|-------------------|-------------------|
| `parse_json()` | ✅ YES | ✅ YES |
| `parse_cef()` | ❌ NO (all strings) | ❌ SKIP |
| `parse_key_value()` | ❌ NO (all strings) | ❌ SKIP |
| `parse_syslog()` | ❌ NO (all strings) | ❌ SKIP |
| `parse_csv()` | ❌ NO (all strings) | ❌ SKIP |

### ❌ Wasteful (non-JSON parser with boolean conversion)

```vrl
# This walks 50-100 fields and converts ZERO booleans
. = map_values(., recursive: true) -> |value| {
    if is_boolean(value) {
        if value == true { "true" } else { "false" }
    } else { value }
}
```

### ✅ Replace with comment

```vrl
# No map_values needed: parser produces no booleans (CEF/KV/syslog/CSV only)
```

### Special case: hybrid parsers

Parsers that use BOTH `parse_cef` AND `parse_json` (e.g. `trendmicro-email-security-cef.vrl` parses JSON from CEF extension) → KEEP `map_values` because JSON portion can produce booleans.

**Applied**: 2026-05-06, removed from 21 non-JSON parsers. Kept in 12 JSON parsers + 1 hybrid.

---

## ⚡ #117 — `parse_key_value` Replaces Multiple `parse_regex` on Same String

**Problem**: Extracting N key=value pairs from the same string using N individual `parse_regex` calls = N regex compilations + N full-string scans.

### ❌ Slow (7 regex calls on same string)

```vrl
# RFC 5424 structured data: [event@123 p1="val1" et="val2" gn="val3" ...]
_m1 = parse_regex(sd, r'p1="(?P<v>[^"]+)"') ?? {}
_m2 = parse_regex(sd, r'et="(?P<v>[^"]+)"') ?? {}
_m3 = parse_regex(sd, r'etdn="(?P<v>[^"]+)"') ?? {}
_m4 = parse_regex(sd, r'hdn="(?P<v>[^"]+)"') ?? {}
_m5 = parse_regex(sd, r'gn="(?P<v>[^"]+)"') ?? {}
_m6 = parse_regex(sd, r'kscfqdn="(?P<v>[^"]+)"') ?? {}
_m7 = parse_regex(sd, r'hip="(?P<v>[^"]+)"') ?? {}
```

### ✅ Fast (1 native KV parse)

```vrl
_sd_fields = parse_key_value(sd, field_delimiter: " ", key_value_delimiter: "=") ?? {}
if exists(_sd_fields.p1) { .description = _sd_fields.p1 }
if exists(_sd_fields.et) { .event.code = _sd_fields.et }
if exists(_sd_fields.gn) { .organization.name = _sd_fields.gn }
# ... access by field name
```

### When to use

✅ **Use `parse_key_value`**: string has ≥3 key=value pairs with consistent delimiter
❌ **Keep regex**: keys overlap (e.g. `key=` and `key_name=`), or values contain unescaped delimiters

**Applied**: kaspersky-security-center-json.vrl (legacy kaspersky-json.vrl) — 7 `parse_regex` → 1 `parse_key_value` (heaviness score 300→240).

---

## ⚡ #118 — Combine Multiple `map_values(recursive)` Into Single Pass

**Problem**: Some parsers had 2 separate `map_values(., recursive: true)` calls — one for empty→null, one for boolean→string. Each = full recursive tree walk.

### ❌ Two passes (2 tree walks)

```vrl
# Pass 1: empty string → null
. = map_values(., recursive: true) -> |value| {
    if is_string(value) { _s = string!(value); if _s == "" { null } else { value }
    } else { value }
}
# Pass 2: boolean → string
. = map_values(., recursive: true) -> |value| {
    if is_boolean(value) { if value == true { "true" } else { "false" }
    } else { value }
}
```

### ✅ Single pass (1 tree walk)

```vrl
. = map_values(., recursive: true) -> |value| {
    if is_string(value) { _s = string!(value); if _s == "" { null } else { value }
    } else if is_boolean(value) { if value == true { "true" } else { "false" }
    } else { value }
}
```

### When applicable

Only for **JSON parsers** that need both operations. Non-JSON parsers skip boolean conversion entirely (#116), so they only have the `compact(string: true)` call (#112).

**Applied**: trendmicro-email-security-cef.vrl — 2 `map_values` → 1 combined pass.

---

## ⚡ #142 — KV Phantom Boolean Prevention

**Problem**: `parse_key_value()` produces only strings. BUT phantom booleans leak into output when:
- **(a)** Log truncated mid-value (syslog MTU 8KB) → orphan word becomes `phantom_word = true`
- **(b)** Vendor sends unquoted value with space: `hb_status=No Heartbeat` → `hb_status="No"` + phantom `Heartbeat=true`
- **(c)** Empty value without quotes: `key= next_key=val` → greedy parse absorbs next pair

**Proven via testing** (2026-05-13): 8 edge cases tested, all phantom booleans caught.

### ✅ Prevention Pattern (lightweight, non-recursive)

```vrl
# Immediately after parse_key_value(), before merge.
# Non-recursive: KV output is flat. Reject corruption; do not silently drop tokens.
_kv_clean = compact(map_values(object(parsed)) -> |value| { if is_boolean(value) { null } else { value } })
if length(_kv_clean) != length(object(parsed)) {
    .parsed_status = "failure"
    .parse_error = "KV parse rejected: malformed bare tokens"
    .index_name = "failed-parse"
} else {
    . = merge(., _kv_clean, deep: true)
}
```

### Why reject (not preserve or silently delete)?

JSON parsers convert booleans to STRINGS because JSON `true`/`false` are legitimate data.
KV phantom booleans are ALWAYS garbage (orphan words from parse corruption). Their presence proves a potentially shifted partial parse, so route the full event to `failed-parse`.

### Performance

| Metric | Cost |
|--------|------|
| Operation | Non-recursive `map_values` (flat root keys only) |
| Per-event | ~50 ops (50 keys × 1 `is_boolean()` check each) |
| Relative | ~2.5% of total parser processing |
| vs recursive | No nested tree walk (KV produces flat output) |

### Scope

| Parser Type | Action | Reason |
|-------------|--------|--------|
| **KV parsers** (`parse_key_value`) | ✅ ADD prevention | Phantom booleans possible from truncation/unquoted |
| CEF parsers (`parse_cef`) | ❌ Skip | CEF has own parsing strategy, no phantom booleans |
| Syslog parsers (`parse_syslog`) | ❌ Skip | Produces structured object, no phantom booleans |
| CSV parsers (`parse_csv`) | ❌ Skip | Column-based, no phantom booleans |
| JSON parsers (`parse_json`) | ❌ Keep bool→string (#116) | JSON booleans are legitimate data |

### Edge cases proven safe (with quotes)

| Scenario | Quoted? | Result |
|----------|---------|--------|
| `key="value with spaces"` | ✅ | Correctly parsed as single value |
| `key="error: x=5 y=10"` | ✅ | `=` inside quotes protected |
| `url="https://...?a=1&b=2"` | ✅ | Full URL preserved |
| `msg="reason=timeout session=expired"` | ✅ | Inner KV protected by quotes |

**Applied**: 2026-05-13, sophos-kv.vrl v3.5.

---

## Cross-References

- Concern #36: `is_nullish()` (related to #82)
- Concern #37: `map_keys()` / `filter()` idioms (related to #84, #113 Option B)
- Concern #38: `compact()` post-merge cleanup (revised by #112)
- Concern #43: Snake_case normalization (revised by #113)
- Concern #68: Empty→null pattern (replaced by #112)
- Concern #75: Multi-pass regex (sometimes intentional)
- Concern #66: raw preservation default; `del(.event.original)` is deprecated/legacy exception only
- Concern #85: `parse_key_value` over regex (extended by #117)
- Concern #92/#93: Array+loop patterns (performance trade-off with #114)
- Concern #1: Boolean conversion (revised by #116 — JSON only, extended by #142 for KV)
- Concern #142: KV phantom boolean prevention (extends #116 — non-recursive nullify for KV parsers)
