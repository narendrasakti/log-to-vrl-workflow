---
description: ECS field mapping philosophy and auto-capture patterns
---

# ECS Mapping Philosophy

> 📋 Extracted from `/log-to-vrl` workflow. Read this before mapping fields.

## 📑 Section Index

> Navigasi hemat token (detail: `.ai/token-optimization.md` Part B). **Jangan baca file penuh (~8K token)** — grep keyword/concern di bawah, baca chunk-nya.

- Filosofi: Analisa Log → Map ECS → Auto-Capture
- Kapan map ke ECS vs keep vendor namespace
- Pattern auto-capture (cross-version safe, concern #129)
- `observer.ip` — selalu validasi + selalu array
- Post-`merge()` field pollution (concern #129)
- Post-ECS cleanup: delete duplicates + remaining fields
- Routing field overwrite: preserve raw (concern #144)
- `host.ip` vs `source.ip`/`destination.ip` (concern #134)
- Link-local IP filtering (concern #133)
- Commonly Missed ECS Mappings
- CEF Custom Fields — label-driven auto-map
- Type / Subtype / Dataset Triplet — Gold Pattern ⭐
- rule.name + event.action — Universal Decision Logic
- Common Mistakes — event.action (kasus nyata audit)
- Index Names Harus Deterministic

## Filosofi: Analisa Log → Map ECS → Auto-Capture Sisanya

> ⚠️ **JANGAN langsung code!** Analisa raw log layer by layer dulu.

**Step analisa:**
1. **Layer 1 — Envelope:** Syslog PRI, timestamp, app tag → biasanya skip (transport info)
2. **Layer 2 — Structure:** JSON root? CEF? KV? Nested objects? → tentukan parse strategy
3. **Layer 3 — Fields:** Untuk SETIAP field, tanya:

```
Field dari log
    │
    ├─ Ada ECS field yang JELAS cocok?
    │   ├─ YA → Map ke ECS (source.ip, rule.name, event.severity_class, dll)
    │   └─ TIDAK
    │       ├─ Mirip tapi AMBIGUOUS? (e.g. "Total Bytes64" ≠ source.bytes)
    │       │   └─ JANGAN PAKSA → Keep raw vendor key as-is
    │       └─ Nggak ada ECS equivalent? (e.g. CPU Util, Avg Flows)
    │           └─ Keep raw vendor key as-is
    │
    └─ Raw passthrough: biarkan vendor-original naming/casing
```

---

## Kapan map ke ECS vs keep vendor namespace

| Pertanyaan | Jawab YA → | Jawab TIDAK → |
|-----------|-----------|--------------|
| Ada ECS field yang **persis** cocok? | Map ke ECS | Keep flat di root |
| Semantiknya **sama persis**? ("Source IP" = source.ip) | Map ke ECS | Keep flat di root |
| Tipe data **kompatibel** dengan ECS? (string IP → ip type) | Map ke ECS | Keep flat di root |
| Fieldnya **selalu ada** di setiap log? | Prioritas tinggi | Auto-capture cukup |
| Fieldnya **dinamis** (beda tiap alert type)? | Auto-capture | Auto-capture |

---

## Pattern VRL untuk raw passthrough (no vendor-key normalization)

```vrl
# 1. Parse nested object (concern #129: cross-version safe — no `!` post-merge)
if exists(parsed."section name") {
    section = object(parsed."section name") ?? {}

    # 2. Map yang JELAS ke ECS (concern #129: post-merge use string() ?? "")
    if exists(section."Source IP") { .source.ip = string(section."Source IP") ?? "" }
    if exists(section."User") { .user.name = string(section."User") ?? "" }

    # 3. Keep original vendor section + keys as raw source-of-truth.
    # ECS fields above are copies/enrichment, not renames.
    . = set!(., ["section name"], section)
}
```

---

## 🌐 `observer.ip` — Selalu Validasi + Selalu Array

**Problem:** Host pada header relay syslog bisa berupa non-IP (angka short, hostname, process ID). Menaruhnya langsung ke `observer.ip` memicu `mapper_parsing_exception`.

```vrl
# ❌ SALAH — tanpa validasi, bisa set "12" atau "ironport.pttimah.co.id"
.observer.ip = [string!(header_parts[1])]

# ✅ BENAR — relay header IP → observer.ip; hostname → observer.hostname
_relay_host = string!(header_parts[1])
if is_ipv4(_relay_host) || is_ipv6(_relay_host) {
    .observer.ip = [_relay_host] # WAJIB array
    .syslog_ip = _relay_host
} else {
    .observer.hostname = _relay_host
    .syslog_hostname = _relay_host
}
```

**Rules:**
- `observer.ip` SELALU `[array]`, bukan plain string
- Validasi dengan `is_ipv4()` atau `is_ipv6()` sebelum assign
- Host relay valid adalah observer; IP → `observer.ip`, non-IP → `observer.hostname`
- Preserve identitas header terpisah sebagai `syslog_ip` atau `syslog_hostname`; jangan hanya menulis `observer.*`

---

## 🧩 Post-`merge()` Field Pollution

Setelah `merge(., parsed)` atau `merge(., kv_obj)`, semua field dari raw log masuk ke root namespace. Fields yang conflic dengan ECS **object paths** harus di-cleanup:

```vrl
# FortiGate KV log punya `user=admin` → setelah merge: .user = "admin" (string!)
# ES expect user sebagai object → mapper_parsing_exception

# ✅ Fix: convert string → user.name, lalu delete raw
# concern #129: cross-version safe pattern (works on Vector 0.36.0 + 0.54.0)
if exists(.user) && is_string(.user) {
    _raw_user = string(.user) ?? ""
    if _raw_user != "" && _raw_user != "system" && !exists(.user.name) {
        .user.name = _raw_user
    }
    del(.user)
}
```

**Fields yang rawan pollution:** `user`, `file`, `url`, `host`, `network`, `event`

---

## 🗑️ Post-ECS Cleanup: Keep Vendor Raw + Handle Remaining Fields

Setelah ECS mapping selesai, ada 2 jenis raw field yang tersisa di root:

1. **ECS-mapped** — sudah di-copy ke ECS path → **KEEP raw vendor field** by default
2. **Non-ECS** — vendor-specific, ga ada ECS equivalent → **biarkan di root** atau namespace ke `{vendor}.*`

### Vendor Namespace: Optional, Bukan Wajib

Tiap vendor punya **index terpisah** (`paloalto-traffic`, `fortigate-traffic`, `f5-asm`) dengan **template terpisah** (`index-template-paloalto.json`, etc.). Artinya:

- `src_zone` di index `paloalto-traffic` dan `src_zone` di index `fortigate-traffic` = **completely independent** di ES
- **Ga ada collision** karena field names ga pernah ketemu di index yang sama
- Vendor prefix (`paloalto.src_zone`) bikin path panjang tanpa benefit nyata

**Kesimpulan:** Non-ECS fields **boleh flat di root** (tanpa vendor prefix). Vendor prefix opsional — pakai hanya jika ada alasan spesifik (e.g. readability di Kibana Discover).

> ⚠️ **Satu-satunya case collision**: kalau bikin cross-vendor index pattern (`*-traffic`) DAN field yang sama punya type beda (integer vs keyword). Ini **index pattern design problem**, bukan parser problem.

### Pattern

```vrl
# --- Setelah semua ECS mapping ---

# 1. KEEP raw fields yang sudah ECS-mapped
.event.action = .action
.rule.name = .bot_name
.observer.hostname = .hostname
.source.ip = .client_ip
.destination.ip = .dest_ip
# raw .action/.bot_name/.hostname/.client_ip/.dest_ip tetap ada

# 2. compact() + empty string cleanup (concern #112)
. = compact(., recursive: true, string: true)

# 3. Remaining non-ECS fields → biarkan di root (flat)
# Tiap vendor punya index sendiri — ga ada collision risk
# Vendor namespace opsional, contoh jika diinginkan:
# .paloalto.src_zone = .src_zone  ← OPSIONAL, bukan wajib
```

**Rules:**
- WAJIB keep raw vendor fields yang sudah di-copy ke ECS (duplicates intentional for audit/replay)
- Delete only runtime/temp/helper fields, resolved CEF labels, syslog internals, invalid typed-field cleanup, or true mapping/path conflicts after raw copied to safe flat field
- Non-ECS fields boleh flat di root — tiap vendor punya index sendiri
- `compact()` setelah ECS mapping, sebelum defaults

### Mapping-Safety: Preserve Raw ≠ Preserve Unsafe Shapes

Parser output must be **mapping-safe** for Elasticsearch/OpenSearch. A parser can pass VRL tests but still break ES ingest if a preserved raw field has unstable shape.

**Mapping-unsafe raw patterns:**
- Same path sometimes scalar, sometimes object
  Example: `entityValue = "user"` in one array item, but `entityValue = { "name": "...", "ips": [...] }` in another.
- Same path sometimes string, number, or array
  Example: `highlightedObjects.value = "cmd"`, `33556`, or `["raw"]`.
- Deep raw nested objects kept after all important ECS/helper fields are already extracted.

**Rules:**
- Default: parse and preserve nested JSON first.
- Extract important data to ECS or flat helper fields.
- Add a marked optional cleanup block (`# NESTED JSON PARENT CLEANUP`) for raw nested parents that are not needed in final output.
- If the analyst needs the raw parent, comment out the relevant `del(.parent)` line and harden the index template for that parent.
- If the raw parent is only for `_source` inspection, prefer `object enabled:false`.
- If raw subfields must be filterable, normalize raw leaf values to string/array-of-string/JSON-string and map `parent.*` leaf paths as `keyword`.
- If raw array/object is investigation-critical, keep it but normalize only the unstable subfield to a stable type.
- Full raw log is still preserved in `event.original`, so deleting mapping-unsafe raw objects is not data loss.

**Array-of-object field/value pattern:**

```json
{
  "highlightedObjects": [
    { "field": "processCmd", "type": "command_line", "value": "powershell ..." },
    { "field": "processPid", "type": "process_id", "value": 33556 }
  ]
}
```

Object arrays do not preserve field/value correlation in simple ES field queries. Preserve the raw array during extraction, but also create direct helper fields:

```text
highlighted.processCmd = "powershell ..."
highlighted.processPid = "33556"
```

Normalize helper/raw `value` fields:
- scalar → string
- array/object → JSON string

Index template should map `highlighted.*` as `keyword`.

---

## 🔄 Routing Field Overwrite: Preserve Raw Value (concern #144)

When a vendor field is **overwritten** (not deleted) for routing purposes, the raw value is silently lost.

```
❌ SALAH — raw vendor type hilang
_type_parts = split(string(.type) ?? "", "::")
.type = downcase(string!(_type_parts[1]))
# "Event::Endpoint::WebControlViolation" → hanya tersisa "endpoint"

✅ BENAR — simpan raw DULU, baru overwrite
_raw_type = string(.type) ?? ""
.event_type = _raw_type                    # preserve full raw value
_type_parts = split(_raw_type, "::")
.type = downcase(string!(_type_parts[1]))  # routing value
```

**`del()` vs Overwrite:**
- `del(.name)` + assign ke `rule.name` = **MOVE** → raw value pindah, tidak hilang → ✅ OK
- `.type = "endpoint"` = **OVERWRITE** → raw value ditimpa → ❌ NOT OK tanpa preserve dulu
- `.group` → `.subtype` tapi `.group` tetap ada = **COPY** → raw preserved → ✅ OK

**Audit checklist (Step 7.5):**
1. Untuk setiap field yang di-OVERWRITE (bukan `del()`), cek: apakah raw value ada di output lain?
2. Kalau tidak → tambahkan flat preserve field (e.g. `event_type`, `raw_group`)
3. `event.original` berisi full raw log tapi bukan substitute — analyst perlu field yang filterable

**Common cases:**
- `.type` overwritten for index routing → preserve as `event_type`
- `.severity` overwritten to numeric + class → preserve via `event.severity_class` (text) or `event.severity` (int)
- `.group`/`.category` lowercased for subtype → keep original alongside, atau jangan transform

---

## 🛡️ `host.ip` vs `source.ip` / `destination.ip` (concern #134)

**`host.ip`** = endpoint di mana event terjadi (ECS `host.*` = the machine being monitored).
**`source.ip`** / **`destination.ip`** = network direction (initiator vs receiver).

```
❌ SALAH — assume endpoint = source/destination
.source.ip = .host.ip    # host bisa victim ATAU attacker tergantung alert

✅ BENAR — only use explicit direction indicators
# Vendor field literally says "src" → safe
if indicator.field == "src" && indicator.type == "ip" { .source.ip = indicator.value }
# host.ip stays as host.ip — no direction assumed
.host.ip = [_first_routable_ipv4]
```

**Rules:**
- `host.ip` = "di mana" (endpoint identity), bukan "dari/ke mana" (network flow)
- `source.ip`/`destination.ip` HANYA di-set kalau vendor **eksplisit** kasih direction
- Mapping host → source/destination = semantic interpretation (concern #87)
- EDR/XDR alerts: endpoint bisa attacker (C2 outbound) ATAU victim (file drop inbound) — role depends on model

---

## 🔗 Link-Local IP Filtering (concern #133)

Saat extract `host.ip` dari **array** vendor IPs, JANGAN ambil `[0]` langsung:

```vrl
# ❌ SALAH — [0] bisa link-local atau IPv6
_host_ip = to_string!(_hips[0])

# ✅ BENAR — loop, skip 169.254.x + IPv6, take first routable
_host_ip = ""
for_each(_ips) -> |_i, _ip| {
    _ip_s = to_string!(_ip)
    if _host_ip == "" && is_ipv4(_ip_s) && !starts_with(_ip_s, "169.254.") {
        _host_ip = _ip_s
    }
}
if _host_ip != "" { .host.ip = [_host_ip] }
```

**Why**: `169.254.x.x` = auto-assigned link-local, not routable, useless for correlation.

---

## �🔍 Commonly Missed ECS Mappings

Banyak vendor fields yang sebenarnya PUNYA ECS equivalent tapi sering dilewat:

| Vendor Field | ECS Field | Notes |
|-------------|-----------|-------|
| `src_zone` / `FromZone` | `observer.ingress.zone` | ECS 8.x |
| `dst_zone` / `ToZone` | `observer.egress.zone` | ECS 8.x |
| `bytes` / `PanOSBytes` | `network.bytes` | Total bytes |
| `bytes_sent` / `out` | `source.bytes` | Sent by source |
| `bytes_received` / `in` | `destination.bytes` | Sent by destination |
| `packets_total` | `network.packets` | Total packets |
| `packets_sent` | `source.packets` | Sent by source |
| `packets_received` | `destination.packets` | Sent by destination |
| `rule_uuid` / `PanOSRuleUUID` | `rule.uuid` | ECS standard |
| `url_category` / `URLCategory` | `rule.category` | Closest ECS fit |
| `session_duration` | `event.duration` | **Nanoseconds!** Multiply × 1,000,000,000 |

> **Tip:** Sebelum assign field ke vendor namespace, cek dulu [ECS Field Reference](https://www.elastic.co/guide/en/ecs/current/ecs-field-reference.html) — mungkin sudah ada ECS path yang cocok.

---

## 🏷️ CEF Custom Fields — Label-Driven Auto-Mapping

### All CEF Custom Field Types

| Prefix | Type | Fields |
|--------|------|--------|
| `cs` | Custom String | `cs1`-`cs6` + `cs1Label`-`cs6Label` |
| `cn` | Custom Number | `cn1`-`cn3` + `cn1Label`-`cn3Label` |
| `c6a` | Custom IPv6 | `c6a1`-`c6a4` + `c6a1Label`-`c6a4Label` |
| `cfp` | Custom Float | `cfp1`-`cfp4` + `cfp1Label`-`cfp4Label` |
| `flexDate` | Flex Date | `flexDate1`-`flexDate2` + labels |
| `flexNumber` | Flex Number | `flexNumber1`-`flexNumber2` + labels |
| `flexString` | Flex String | `flexString1`-`flexString2` + labels |
| `deviceCustomDate` | Device Date | `deviceCustomDate1`-`deviceCustomDate2` + labels |

Custom fields **tidak punya meaning fixed** — isinya context-dependent per log type dan per vendor (FortiGate cs4 ≠ Palo Alto cs4 ≠ F5 cs4).

### Recommended: `translate_custom_fields: true`

`parse_cef()` dengan opsi ini **otomatis** pair label → value untuk SEMUA type di atas:

```vrl
# parse_cef translates: cs1=value cs1Label=Rule → field "Rule" = value
parsed, err = parse_cef(cef_str, translate_custom_fields: true)
```

Setelah merge, translated labels masih pakai original casing/spacing (e.g. `"Destination IPv6 Address"`). Raw vendor keys yang lolos output **tetap original**; jangan `map_keys()`/manual snake loop. ECS/helper mapping adalah copy/enrichment, bukan rename.

**Result:**
- `cs1Label=Rule` → `.Rule` → copy to `rule.name`; cleanup `cs1Label`/`cs1` residue (#179)
- `c6a3Label=Destination IPv6 Address` → `."Destination IPv6 Address"` tetap raw-original kalau tidak dibuat helper eksplisit
- `cfp1Label=Risk Score` → `."Risk Score"` tetap raw-original kalau tidak dibuat helper eksplisit

### ECS-specific exceptions

Handle **sebelum** normalization loop — map known labels to ECS, lalu delete raw:

```vrl
# Known labels → ECS (concern #129: post-merge use string() ?? "", not string!())
if !is_nullish(.Rule) { .rule.name = string(.Rule) ?? "" }
if !is_nullish(.FromZone) { .observer.ingress.zone = string(.FromZone) ?? "" }
if !is_nullish(.ToZone) { .observer.egress.zone = string(.ToZone) ?? "" }
# ... then del(.Rule), del(.FromZone), del(.ToZone)

# cn* dengan range check untuk integer fields
if exists(.cn1) {
    _val, _err = to_int(.cn1)
    if _err == null && _val >= 100 && _val <= 599 {
        .http.response.status_code = _val
    }
}
```

> **Tip:** Unknown/new labels otomatis jadi snake_case flat field di root. Ga perlu tambahin code untuk setiap label baru.

---

## 🏆 Type / Subtype / Dataset Triplet — Gold Pattern

**The single most important filtering dimension in Kibana.** Saat `index_name` flat (1 index per vendor — concern #45), tiga field ini jadi PRIMARY routing/filter mechanism untuk SOC analysts.

### Core Principle: Based on Data, Not Assumptions

```
┌─────────────────────────────────────────────────────────────┐
│  .type     = vendor's NATIVE classification field           │
│              ↑ Direct copy/preserve. If missing → SKIP      │
│  .subtype  = vendor's NATIVE sub-classification field       │
│              ↑ Direct copy/preserve. If missing → SKIP      │
│  event.dataset = "{vendor}.{type}-{subtype}"                │
│              ↑ Hierarchical. Set AFTER type routing.         │
│              ↑ Falls back: "{vendor}.{type}" or "{vendor}"  │
└─────────────────────────────────────────────────────────────┘
```

### 🔴 Absolute Rule: No Field? Don't Set.

| Scenario | Action |
|----------|--------|
| Vendor sends `type=utm` | `.type = "utm"` ✅ direct copy/preserve |
| Vendor sends `subtype=ips` | `.subtype = "ips"` ✅ direct copy/preserve |
| Vendor has NO type/classification field | `.type` **NOT SET** ❌ jangan invent |
| Vendor has NO subtype field | `.subtype` **NOT SET** |
| ❌ `type = "http"` (Cloudflare has no `type` field) | Invented category — concern #87 |
| ❌ `type = "account"` (MikroTik regex-derived) | Invented from parsing logic — concern #87 |

### Why direct copy only (concern #87)?

| Approach | Concern violation | Filter side-effect |
|----------|-------------------|---------------------|
| ❌ Invented: `type = "http"`, `type = "malop"` | No vendor field says "http" | Analyst assumes vendor has this category — misleading |
| ❌ Lookup table: `firewallManaged → "waf"` | Interpretation — we coin a new label | Filter `subtype:waf` doesn't match vendor docs |
| ❌ Regex-derived: `type = "account"` from syslog body | Multi-step interpretation, fragile | Future log format changes break everything |
| ✅ Direct copy: `type = string(.type)` | Zero interpretation | Filter values **identical to vendor's own terminology** |

### `event.dataset` Format (concern #77, #148)

```
IF type + subtype exist:  "{vendor}.{type}-{subtype}"    → "fortigate.utm-ips"
IF type only:             "{vendor}.{type}"              → "crowdstrike.automated-lead"
IF nothing available:     "{vendor}"                     → "mikrotik"
```

**Timing**: ALWAYS set AFTER type/subtype routing. Never before.

**Benefits of `type-subtype` format:**
- **Wildcard-friendly**: `event.dataset: fortigate.utm*` → all UTM events
- **Hierarchy in 1 field**: analyst sees both category AND sub-category
- **No info loss**: both type and subtype encoded

### Array Source Fields

Beberapa vendor kirim classification sebagai array (e.g., Cloudflare `FirewallMatchesSources`):

```vrl
# Take [0] as .type, store full array for comprehensive filtering
if exists(.FirewallMatchesSources) && is_array(.FirewallMatchesSources) {
    _arr = array!(.FirewallMatchesSources)
    if length(_arr) > 0 {
        _first = to_string(_arr[0]) ?? ""
        if _first != "" { .type = downcase(_first) }
    }
    # Store full array — ES array queries still work: cloudflare.firewall_sources: firewallManaged
    .cloudflare.firewall_sources = _arr
}
```

### Canonical implementations

```vrl
# ─── FortiGate CEF (type + subtype from vendor fields) ──────────
# Vendor sends: cat=utm:ips, subtype=ips, type=utm
.type = downcase(string(.type) ?? "")           # vendor field ✅
.subtype = downcase(string(.subtype) ?? "")     # vendor field ✅
if .subtype != "" {
    .event.dataset = "fortigate." + .type + "-" + .subtype
} else {
    .event.dataset = "fortigate." + .type
}

# ─── Cloudflare JSON (type from array, no subtype) ──────────────
# Vendor sends: FirewallMatchesSources (array) — NO "type" field
# .type = [0] of array = primary security module
# .subtype = NOT SET (vendor has only 1 classification level)
if _has_fw_source {
    .type = downcase(_first_source)               # "firewallmanaged"
    .event.dataset = "cloudflare." + .type
} else {
    .event.dataset = "cloudflare"                  # bare — no classification
}

# ─── CrowdStrike JSON (type from vendor, subtype for IDP) ───────
# Vendor sends: .type = "automated-lead" or "idp-session-..."
.type = downcase(to_string!(.type))               # vendor field ✅
if _is_idp {
    .type = "idp"
    .subtype = _idp_remainder                      # vendor sub-classification
    .event.dataset = "crowdstrike.idp-" + .subtype
} else {
    .event.dataset = "crowdstrike." + .type
}

# ─── MikroTik Syslog (NO vendor classification field) ───────────
# Vendor sends: syslog body text only — no type/subtype fields
# .type = NOT SET
# .subtype = NOT SET
.event.dataset = "mikrotik"                        # bare — syslog needs research
```

### Per-format classification summary

| Format | `.type` source | `.subtype` source | `.type` available? |
|--------|---------------|-------------------|-------------------|
| **KV** (FortiGate) | `type=` field | `subtype=` field | ✅ Always |
| **CEF** (Checkpoint) | `deviceProduct` | — | ✅ Always |
| **JSON** (CrowdStrike) | `.type` field | IDP split | ✅ Always |
| **JSON** (Cloudflare) | `FirewallMatchesSources[0]` | — | ⚠️ Empty on passthrough |
| **JSON** (Cortex XDR) | — | — | ❌ No vendor field |
| **Syslog** (MikroTik) | — | — | ❌ No vendor field |
| **Syslog** (general) | — | — | ⏳ Case-by-case research needed |

### Syslog Vendors — Pending Research

Syslog parsers yang belum ada natural type/subtype determination:
- `.type` dan `.subtype` assignments yang di-derive dari regex routing = **invented**
- Perlu collect lebih banyak production samples per vendor
- Sampai research selesai: `event.dataset = "{vendor}"` (bare)
- Internal routing logic (`_matched`, `event.category`, `event.type`) tetap jalan — cuma `.type` output yang pending

### Kibana filter examples

```kql
event.dataset: fortigate.utm*                  # all UTM (ips, app-ctrl, webfilter, virus)
event.dataset: fortigate.utm-ips               # IPS only
event.dataset: cloudflare.firewallmanaged      # Cloudflare WAF managed rules
event.dataset: crowdstrike.idp*                # all CrowdStrike IDP
event.dataset: mikrotik                        # all MikroTik (bare — no classification)
cloudflare.firewall_sources: firewallCustom    # array field query — any position
```

> 📖 Concern references: #77 (event.dataset format), #87 (zero interpretation), #121 (subtype conditional), #148 (timing)

---

## 🎯 rule.name + event.action — Universal Decision Logic

Companion ke Type/Subtype/Dataset triplet di atas. Lima field ini = **complete routing output** setiap parser.

### Field Summary (semua 5)

| Field | Purpose | Source | Set when? |
|-------|---------|--------|-----------|
| `.type` | Vendor classification | Vendor NATIVE type/classification field | Only if vendor provides it |
| `.subtype` | Vendor sub-classification | Vendor NATIVE subtype field | Only if vendor provides it |
| `event.dataset` | `"{vendor}.{type}-{subtype}"` | Derived from ROUTED `.type`/`.subtype` | ALWAYS — after type routing |
| `rule.name` | **What happened** (primary search) | Raw vendor event name/description | Only if extractable from vendor data WITHOUT concatenation |
| `event.action` | **What action was taken** | SEPARATE vendor action field only | Only if vendor provides dedicated action field |

### 🔴 Absolute Rules (concern #87, #104, #128)

1. **BASED ON DATA** — Semua 5 field HANYA dari vendor data. Kalau vendor ga kirim → **JANGAN SET**. Berlaku untuk type, subtype, rule.name, dan event.action.
2. **NO CONCATENATION** — `"logged-" + _direction` ❌, `"hardware-offloading-" + _state` ❌. Kalau natural text tidak available as-is → jangan set.
3. **NO INVENTION** — `"link-up"`, `"ctsync"`, `"unknown"`, `"http"`, `"account"` bukan vendor data. Ini custom label buatan parser → concern #87.
4. **NO DUPLICATION** — Kalau `rule.name = X` dan `event.action = X` → hapus `event.action` (concern #104).
5. **event.action REQUIRES SEPARATE FIELD** — HANYA set kalau vendor **eksplisit** kirim field action/disposition/act yang BERBEDA dari event name.
6. **Syslog body → event.original** — Kalau body tidak bisa di-split ke structured fields secara clean → `event.original` sudah preserve. Jangan paksa ke `rule.name`.

### Decision Tree: `rule.name`

```
rule.name — "What happened?"
│
├─ JSON parser:
│   ├─ Vendor has `.name`/`.display_name`/`.description`? → direct assign ✅
│   └─ No name field? → DON'T SET
│
├─ CEF parser:
│   └─ CEF header field `name` (field 6) → direct assign ✅
│
├─ KV parser:
│   ├─ Vendor has event name/msg/description field? → direct assign ✅
│   └─ No name field? → DON'T SET
│
└─ Syslog parser:
    ├─ Tier 1 (structured body: KV/JSON in body):
    │   └─ Extract event name from structured data → direct assign ✅
    ├─ Tier 2 (regex-parseable body):
    │   ├─ Regex captures a CLEAN event name as named group? → direct assign ✅
    │   │   Example: r'(?P<action>device changed|package channel changed)'
    │   │   → rule.name = _action ("device changed") — raw substring, no concat
    │   └─ No clean single name extractable? → DON'T SET
    │       Body preserved in event.original — sufficient for investigation
    └─ Tier 3 (unparseable body):
        └─ NEVER SET (concern #125)
```

**Key test**: "Can I assign `rule.name` from a SINGLE variable that contains raw vendor text?"
- YES → assign ✅
- NO (needs `+` operator) → don't set ❌

### Decision Tree: `event.action`

```
event.action — "What action was taken?"
│
├─ JSON: vendor has SEPARATE `.action`/`.disposition`/`.pattern_disposition_description`?
│   ├─ YES → direct assign ✅ (must be DIFFERENT field from rule.name source)
│   └─ NO → DON'T SET
│
├─ CEF: extension `act` exists?
│   ├─ YES → direct assign ✅ (CEF act = dedicated action field)
│   └─ NO → DON'T SET
│
├─ KV: vendor has dedicated `action=` field?
│   ├─ YES → direct assign ✅
│   └─ NO → DON'T SET
│
└─ Syslog: vendor body has SEPARATE action word/field?
    ├─ Almost NEVER — syslog body biasanya 1 combined message
    └─ DEFAULT: DON'T SET
```

### Per-Format Examples

**JSON — CrowdStrike:**
```json
// Input fields from vendor:
{ "name": "SuspiciousDomainReplication",
  "pattern_disposition_description": "Process Blocked",
  "type": "idp-session-source-user-endpoint-target-info" }

// Output:
rule.name = "SuspiciousDomainReplication"           // .name → direct assign ✅
event.action = "Process Blocked"                    // SEPARATE field ✅
.type = "idp"                                       // vendor field, routed
.subtype = "session-source-..."                     // vendor sub-classification
event.dataset = "crowdstrike.idp-session-source-..."// type-subtype format
```

**CEF — F5 ASM:**
```
// CEF header: name = "SQL Injection Attack"
// Extensions: act=blocked cat=web-attacks

rule.name = "SQL Injection Attack"   // CEF name field ✅
event.action = "blocked"             // CEF act field ✅ (SEPARATE)
.type = from routing                 // depends on vendor classification
event.dataset = "f5-asm.{type}"
```

**KV — FortiGate:**
```
// type=utm subtype=ips action=dropped attack="MS.SMB.Server..."

rule.name = "MS.SMB.Server..."       // attack field ✅
event.action = "dropped"             // SEPARATE action field ✅
.type = "utm"                        // vendor type field ✅
.subtype = "ips"                     // vendor subtype field ✅
event.dataset = "fortigate.utm-ips"  // type-subtype format
```

**JSON — Cloudflare:**
```json
// Input fields from vendor:
// FirewallMatchesSources: ["firewallManaged"], SecurityAction: "log"
// SecurityRuleDescription: "Drupal - CVE:CVE-2018-7600"

rule.name = "Drupal - CVE:CVE-2018-7600"     // SecurityRuleDescription ✅
event.action = "log"                           // SecurityAction ✅ (SEPARATE field)
.type = "firewallmanaged"                      // FirewallMatchesSources[0] ✅
event.dataset = "cloudflare.firewallmanaged"

// Passthrough request (no security match):
// FirewallMatchesSources: []
rule.name = NOT SET                            // no security rule matched
event.action = NOT SET                         // no SecurityAction
.type = NOT SET                                // empty array → no classification
event.dataset = "cloudflare"                   // bare
```

**Syslog — MikroTik:**
```
// body: "device changed by winbox-3.43/tcp-msg(winbox):ssh@192.168.20.11 (/interface set ...)"
// regex captures: (?P<action>device changed|package channel changed)

rule.name = "device changed"         // regex named group, raw substring ✅
event.action = NOT SET               // no separate action field
.type = NOT SET                      // no vendor classification field
event.dataset = "mikrotik"           // bare — syslog, pending research

// body: "user ssh logged in from 192.168.20.11 via winbox"
// regex captures: username, direction, ip, method — but also (?P<login_event>logged in|logged out)

rule.name = "logged in"              // regex named group ✅ (raw substring, no concat)
event.action = NOT SET               // no separate action field
.type = NOT SET
event.dataset = "mikrotik"
// body preserved in event.original ✅

// body: "CTSYNC Backup ready"
// entire body IS the event description

rule.name = "CTSYNC Backup ready"   // _body = full body ✅ (no concat)
event.action = NOT SET
.type = NOT SET
event.dataset = "mikrotik"
```

### `event.dataset` — Timing + Format Rule (concern #148)

```vrl
# ❌ SALAH — set BEFORE type routing, old format
if exists(.type) {
    .event.dataset = "crowdstrike." + string(.type) ?? ""
}

# ✅ BENAR — set AFTER type routing, type-subtype format
if exists(.type) && exists(.subtype) && !is_nullish(.subtype) {
    .event.dataset = "{vendor}." + downcase(to_string!(.type)) + "-" + downcase(to_string!(.subtype))
} else if exists(.type) {
    .event.dataset = "{vendor}." + downcase(to_string!(.type))
} else {
    .event.dataset = "{vendor}"   # bare — no vendor classification available
}
```

> 📖 Concern references: #87 (no fabrication), #104 (no duplication), #105 (rule.name = vendor data), #128 (rule.name vs event.action separation), #148 (timing + format)

---

## ❌ Common Mistakes — event.action

Kasus nyata yang ditemukan saat audit (jangan ulangi):

| Vendor | Salah | Benar | Alasan |
|--------|-------|-------|--------|
| GuardDuty | `event.action = "Recon:EC2/PortProbeUnprotectedPort"` | `rule.name = detail.type` | Finding type = classification, bukan action |
| Microsoft 365 | `event.action = "UserLoginFailed"` | `rule.name = Operation` | Operation = event name, bukan action taken |
| AWS CloudTrail | `event.action = "AwsApiCall"` | `event_type = eventType` | Log format classification, bukan action |
| FortiSIEM | `event.action = "active"` | `.incident_status = "active"` | Incident status = result state, bukan action. `event.outcome` blacklisted — vendor values bukan ECS-standard |
| Microsoft Defender | `event.action = "failed"` | `.alert_status = "failed"` | Alert status = result state, bukan action. `event.outcome` blacklisted — vendor values bukan ECS-standard |
| Aruba WLC | `event.action = "authentication-failure"` | `rule.name = _msg_clean` | Fabricated dari keyword detection — concern #87 |
| Palo Alto LF | `rule.name = "THREAT"` | `rule.name = .Rule` (cs1) | CEF header Name = log type label, bukan threat name |

**Test cepat:** tanya "apakah ini verb/disposition yang device lakukan terhadap traffic?" → kalau TIDAK → jangan masuk `event.action`.

---

## 📁 Index Names Harus Deterministic

```vrl
# ❌ SALAH — dynamic dari field value → unlimited index names
.index_name = "fortiweb-" + string!(.cat)
# Bisa produce: fortiweb-http-protocol-constraints, fortiweb-known-attacks, dll
# → Tiap index butuh template tersendiri di ES

# ✅ BENAR — fixed set
if _cat == "attack" || contains(_cat, "signature") {
    .index_name = "fortiweb-attack"
} else if contains(_cat, "http") || _cat == "traffic" {
    .index_name = "fortiweb-traffic"
} else if contains(_cat, "event") {
    .index_name = "fortiweb-event"
} else {
    .index_name = "fortiweb-other"
}
```

**Rule:** Index names harus **bounded dan predictable** — gunakan 3-4 fixed values per vendor.
