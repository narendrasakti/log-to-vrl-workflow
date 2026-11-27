---
description: Index template generation rules with auto-detect date/IP/integer fields
---

# Index Template Generation Guide

> 📋 Extracted from `/log-to-vrl` workflow. Read this at Step 9.

## Overview

Setelah VRL test PASS, generate dua API shape dengan mapping identik di folder parser.

**Files:**
- `vrl-parsers/{vendor}/index-template-{vendor}.json` — legacy `_template`
- `vrl-parsers/{vendor}/index-template-{vendor}-composable.json` — composable `_index_template`

---

## Rules

1. `date_detection: false` — **WAJIB** (prevents ES auto-detection mapping string dates)
2. **Auto-scan** parser output → detect ALL date/IP/integer fields
3. Explicit map semua typed fields di `properties`
4. Kedua file DevTools-ready — pilih satu sesuai API cluster; jangan install keduanya bersamaan
5. **DUA file per vendor, satu schema** — legacy `index-template-{vendor}.json` dan composable `index-template-{vendor}-composable.json` masing-masing cover every emitted device route: flat `{vendor}`, finite typed/grouped routes, dan `{vendor}-other`. Mapping bodies wajib identik. Default: `"{vendor}*"`; use exact `{vendor}` plus `{vendor}-*` only when the full vendor prefix overlaps another parser. Shared `index-template-failed-parse*.json` alone owns `"failed-parse*"`.
6. **Preserve live schema; remove stale mappings deliberately** — add explicit mappings for newly emitted typed fields. Remove a mapping only when the parser no longer emits that path and active-index compatibility/rollover impact has been checked. Dead mappings are not permanent API contracts.
7. **Dynamic mapping policy** — dynamic mapping requires one explicit string policy (`text` + `.keyword`, or keyword-only). Use keyword-only strings with `ignore_above` when field-cardinality risk is material; monitor field count plus bulk item failures. Changing string policies is a schema change. Dynamic mapping does not make an explicitly mapped scalar accept an object.
8. **Mapping-safety hardening** — explicit map operational/routing fields (`event.dataset`, `event.id`, `index_name`, `type`, and vendor-provided `rule.*`), typed fields, searchable ECS fields, extracted indicators, and compatibility helpers.
9. **No blind IP wildcard mapping** — JANGAN dynamic-map `*ip*`/`*ip`/`ip_*` sebagai `ip`. Map hanya field IP yang parser validate (`is_ipv4`/`is_ipv6`) atau ECS IP target. Vendor passthrough IP-ish (`data.srcip`, `clientIp`, `ipAddress`) harus sanitized/delete invalid sebelum index, atau biarkan string keyword jika semantik/value tidak stabil.
10. **Mandatory endpoint tuple mapping** — kalau parser emits/fallback `source.ip`, `destination.ip`, `source.port`, `destination.port`, index template WAJIB map ke `ip` + `ignore_malformed` dan `integer` supaya fallback `0.0.0.0`/`0` tidak dynamic-map salah.
11. **NAT placeholder rule** — `source.nat.ip`/`destination.nat.ip` NEVER fallback ke `0.0.0.0`; `source.nat.port`/`destination.nat.port` NEVER fallback ke `0`. NAT field hanya ada kalau raw NAT value valid/non-placeholder. Endpoint fallback `source.ip = "0.0.0.0"` tetap allowed sebagai last-resort dashboard anchor.
12. **DevTools header expected** — legacy starts with `PUT _template/{vendor}`; composable starts with `PUT _index_template/{vendor}`. IDE JSON lint may fail. Validate each body with `tail -n +2 FILE | python3 -m json.tool`.
13. **Endpoint and envelope must match** — legacy uses top-level `settings`/`mappings` plus `order`; composable uses `template.settings`/`template.mappings` plus `priority`. Never change only the endpoint. Lihat Template Skeleton di bawah.
14. **Restricted settings** — allow only `number_of_shards: "1"`, `number_of_replicas: "0"`, `refresh_interval: "5s"`, plus a documented `index.mapping.total_fields.limit`/`mapping.total_fields.limit` when measured field cardinality requires it. A higher limit delays field-limit rejects; it does not fix mapping explosion. **JANGAN `index.default_pipeline`** (missing/conflicting server-side pipeline can reject every document). Enrichment stays in VRL/Vector. JANGAN `number_of_replicas: 1`.
15. **No forbidden ECS fields in `properties`** — JANGAN map `event.kind`/`event.category`/`event.type`/`event.outcome` (concern #87 — parser tidak boleh produce field ini, jadi mapping-nya = noise). Dynamic templates may map ordinary strings through the selected explicit string policy.

---

## 🔍 Auto-Detect Date Fields (WAJIB!)

> ⚠️ Setelah merge, BANYAK raw fields yang tetap di root level (karena kita keep vendor data).
> Field-field date ini HARUS di-map explicit, karena `date_detection: false`.

### Cara scan:
1. **Run test** → lihat output JSON
2. **Scan SEMUA field** yang value-nya format: `YYYY-MM-DDTHH:MM:SS...Z`
3. **Termasuk retained raw root dan nested fields**: `detectedDateTime`, `lastUpdatedDateTime`, `threatInfo.createdAt`, `sentinelone.agent.last_active_date`, dll
4. **Map SEMUA** ke `{ "type": "date", "ignore_malformed": true }` di **kedua** index template: legacy dan composable.
5. Jangan percaya static checker saja. Ia hanya menemukan fields assigned from timestamp functions; raw ISO date strings preserved by `merge()` are a known blind spot. Output-value scan menentukan patch template.
6. Setelah patch, rerun test, `scripts/check-template-mapping.sh {vendor}`, dan `python3 scripts/verify_index_templates.py`. Template changes do not repair existing indices: verify active mapping and roll over/reindex if type differs.

### Sumber date fields:

| Sumber | Contoh |
|--------|--------|
| Raw root fields (dari merge) | `createdAt`, `updatedAt`, `lastActiveDate`, `scanStartedAt` |
| ECS mapped fields | `timestamp`, `@timestamp`, `event.created` |
| Vendor namespace | `sentinelone.agent.last_active_date`, `sentinelone.agent.registered_at` |
| Raw nested objects (dari merge) | `threatInfo.createdAt`, `agentRealtimeInfo.scanFinishedAt` |

### Epoch timestamps — convert in place, map as `date`

For vendor fields whose value is Unix epoch seconds/milliseconds/nanoseconds and whose semantic is a timestamp:

1. Parse the numeric input with a guarded conversion.
2. Replace the emitted vendor field in place with `from_unix_timestamp` using its documented unit.
3. Copy that typed value to the applicable ECS field, such as `event.created` or `timestamp`.
4. Map the original vendor field as `date`, never `long`, in both legacy and composable templates. Use `"format": "strict_date_optional_time||epoch_millis"` when a rollout must accept legacy epoch-millisecond documents as well as the new ISO timestamp output.
5. Review the active index mapping and roll over to a new index before deployment when the current field is `long`; template changes are not retroactive.

```vrl
_epoch_ms, _epoch_ms_err = to_int(.creation_time)
if _epoch_ms_err == null {
    .creation_time = from_unix_timestamp!(_epoch_ms, unit: "milliseconds")
    .event.created = .creation_time
}
```

Do not convert counters, durations, identifiers, or numeric fields merely because they look epoch-like. Keep numeric retention only when explicitly required by a downstream consumer; otherwise a timestamp field must emit a timestamp.

### ⚠️ Lesson Learned: Kenapa ini penting?

Tanpa explicit date mapping + `date_detection: false`:
- ES auto-maps date strings as **text** → Kibana time filter **TIDAK BEKERJA**
- Kalau pakai `date_detection: true` → ES auto-detect bisa bikin **`mapper_parsing_exception`** kalau ada inconsistent date formats
- **Best practice:** `date_detection: false` + explicit map ALL date fields

### Fail-closed parser rule for date fields

Kalau parser mempertahankan raw date field yang di-map sebagai `date`, parser harus:

1. Parse sukses → assign timestamp ke field tersebut
2. Parse gagal → `del()` raw field tersebut

Jangan biarkan invalid date string masuk ke field yang sudah di-map sebagai `date`, karena ES bisa reject dokumen/batch.

---

## 🔍 Auto-Detect IP Fields

Scan parser output untuk field yang berisi IP addresses:

| Typical IP Fields | Type |
|-------------------|------|
| `source.ip`, `destination.ip` | `ip` |
| `source.nat.ip`, `observer.ip` | `ip` |
| `{vendor}.*.gateway_ip` etc. | `ip` |

### Raw vendor typed fields — preserve + type (WAJIB)

Raw preservation is not a reason to let stable native fields fall through to the keyword dynamic template. If a retained vendor field is consistently an IP, port, counter, or timestamp, explicitly map its **original field name** to the correct type. Do not force an ECS mapping when direction or semantics are unproven.

| Native evidence | Template mapping | ECS action |
|---|---|---|
| `trans_src`, `real_server`, `resip` | `{ "type": "ip", "ignore_malformed": true }` | retain native name; map ECS only with proven direction/meaning |
| `trans_src_port`, `backend_port` | `{ "type": "integer", "ignore_malformed": true }` | retain native name |
| `bytes`, `ibytes`, `obytes` | `{ "type": "long", "ignore_malformed": true }` | retain native name; optional direct ECS copy only when direction is proven |

This keeps raw evidence searchable with correct range/IP queries while avoiding invented NAT/backend ECS semantics. Include every emitted raw typed field in both legacy and composable templates.

---

## 🔍 Auto-Detect Integer/Long Fields

| Typical Integer Fields | Type |
|------------------------|------|
| `source.port`, `destination.port` | `integer` |
| `event.severity` | `integer` |
| `event.severity_class` | `keyword` |
| `file.size` | `long` |
| `{vendor}.*.cpu_count`, `*.total_memory` | `integer` |
| `{vendor}.*.active_threats` | `integer` |

---

## 🛡️ Mapping-Safety Review (WAJIB)

Parser test PASS hanya membuktikan VRL valid. Itu **belum** membuktikan output aman untuk Elasticsearch/OpenSearch mapping.

### Rolling-update ingest safety

Parser/template changes must be compatible with the currently active index mapping. A template change only affects new indices; it does not repair today's already-created index. Default to "no ingest drop" over ECS purity.

| Change | Risk | Safe rollout |
|--------|------|--------------|
| New nested object under a possibly scalar root (`user_agent.original`, `host.name`, `service.name`, `application.name`, `client.application.name`, `source.as.number`) | Existing index may already map root as `text`/`keyword` → `mapper_parsing_exception` / dropped batch | Use new flat `snake_case` field (`user_agent_original`, `host_name`, `service_name`, `application_name`, `client_application_name`, `source_as_number`) unless mapping is proven object-compatible or rollover/reindex is planned |
| Existing field type change (`keyword` ↔ `long`, `text` ↔ object, scalar ↔ array/object) | Cross-index conflict or immediate doc reject | Keep old field type; add new field name for new type |
| Relying on updated `index-template-*.json` only | Active daily index still has old mapping | Patch parser to emit mapping-compatible output; rollover/reindex separately if needed |

### Polymorphic path decision matrix (concern #137)

A supplied sample set is not a schema contract. For each path known or suspected to vary across event families, test object, string, number, boolean, array, and null where plausible, then choose behavior from the **active index mapping**:

| Active mapping | Incoming variant | Safe parser behavior |
|----------------|------------------|----------------------|
| Scalar (`keyword`/`text`) | Scalar | Keep at original path; normalize only if the scalar subtype itself varies |
| Scalar (`keyword`/`text`) | Object/array | `encode_json()` at the original path so every indexed value remains scalar |
| Object with proven stable descendants | Compatible object | Keep unchanged |
| Object | String/number/boolean/array | Copy the whole value to a new flat `snake_case` keyword helper, then `del()` the conflicting original path |
| Object with free-form or polymorphic descendants | Object/any | Extract searchable helpers, serialize the whole parent to a new flat keyword helper, then `del()` the parent |
| Unknown | Any mixed shape | Use a new flat helper or obtain active-mapping proof; do not claim the nested path is safe |

Same outer object shape does not prove safety; every indexed descendant must remain type-compatible. For rolling updates, parser-side whole-parent quarantine is the safe default because it also protects active indices. `{ "type": "object", "enabled": false }` is allowed only when the parent is always an object, descendants are needed only in `_source`, and the new-index/rollover plan is explicit; it does not repair an active mapping.

`event.original` must retain the exact source. Never stringify a non-object at a path already mapped as object: Elasticsearch still sees a concrete value where an object is required. `text` and `keyword` are both scalar mappings; switching between them cannot make an object acceptable.

Bulk response validation also matters: Elasticsearch/OpenSearch Bulk API may return HTTP 200 while individual items contain `status: 400`, `errors: true`. Vector treats mapping rejects as non-retriable and drops those documents. Check item-level results and sink error metrics, not HTTP status alone.

### Red flags

| Pattern | Risk | Fix |
|---------|------|-----|
| Same path sometimes scalar, sometimes object | `can't merge a non object mapping ... with an object mapping` | Apply the active-mapping decision matrix above; direction matters |
| Same path sometimes string, number, array | ES dynamic mapping conflict / document reject | Normalize the specific unstable leaf to one scalar type; preserve raw in `event.original` |
| Array of objects `{field,type,value}` | Query can lose relationship between field and value | Preserve raw during extraction, add helper fields like `highlighted.<field>` / `indicator.<field>` |
| Array-of-objects kept as JSON-string (`encode_json`) for mapping-safety → values become **un-filterable** in Kibana (effective `text`, full-text only — no `keyword` term-filter / aggregation / viz) | SOC can't `field: value` filter or build visualizations on the data | Extract the meaningful repeated scalar (name/id/`value.raw`/category) into ONE flat snake_case **`keyword` array** alongside the raw JSON-string; multi-value → array (don't overwrite). Map helper `keyword` (or `dynamic_template path_match`). Raw stays in field + `event.original`. NOT recursive `parse_json` (→ explosion). Leave generic `<field>_json` for unknown/variable nested (concern #175, companion of #171) |
| Raw date field mapped as `date` but parse can fail | `mapper_parsing_exception` | Parse success → timestamp; parse fail → `del()` |
| **Raw STRING disimpan ke field yg template-nya `date`** (mis. `.high_res_timestamp = _hrt_str`) | Index lama dynamic-map `text`, template baru `date` → **field type conflict across indices** (Kibana: "type changes across indices", field unusable utk agg) | JANGAN assign string mentah ke field date — hanya hasil `parse_timestamp` sukses, else UNSET. Conflict existing → aging-out/reindex (concern #178) |
| Raw field mapped as `ip` but may contain `N/A`, `-`, hostname | `mapper_parsing_exception` | Validate/sanitize before sink |
| Timestamp naif diparse hardcode `Asia/Jakarta` padahal log bawa tz (mis. CEF `dtz=UTC`) | `event.created`/`start` geser ±7 jam | Baca tz dari log: `_dev_tz="Asia/Jakarta"; if dtz∈{UTC,GMT} {_dev_tz="UTC"}` → pakai di `parse_timestamp`. Office-hours tetap `Asia/Jakarta` (display) (concern #178) |
| Helper IP array (e.g. `node_ips` from vendor `nodes[].ips`) pushed **unvalidated**, mapped `ip` | One bad value → that doc dropped | Map vendor helper IP arrays as **`keyword`**; build ONE ECS **`related.ip`** with per-value `is_ipv4`/`is_ipv6` validation as the `ip`-typed CIDR/range pivot (concern #173) |
| Endpoint/asset or user-centric event has IP only in `host.ip` or in indicators/highlight → dashboards keyed on `source.ip` see nothing | "Missing" IPs; correlation gaps | **Scoped exception to concern #134:** only for documented non-network-flow EDR/EPP/identity events, when no directional source exists, fallback `source.ip` ← first valid non-link-local `host.ip`; keep `host.ip`. Never apply to network-flow events or ambiguous endpoint direction. Seed `related.ip` with validated indicator/highlight values (concern #174). For IP lists, collect all routable IPv4/IPv6; skip link-local `169.254.0.0/16`, `fe80::/10`, loopback. Map validated `related.ip` as `ip`; preserve the full raw list as `keyword`. |

### STANDARD: `ignore_malformed` di semua field `date`/`ip` (concern #178)

Setiap field bertipe `date` atau `ip` di index template **WAJIB** `"ignore_malformed": true`:

```json
"@timestamp":       { "type": "date", "ignore_malformed": true },
"timestamp":        { "type": "date", "ignore_malformed": true },
"source.ip":        { "type": "ip",   "ignore_malformed": true },
"observer.ip":      { "type": "ip",   "ignore_malformed": true }
```

Tanpa ini, **satu** value jelek (string non-tanggal / IP invalid) → ES tolak **seluruh dokumen** → "log ga masuk". Dengan `ignore_malformed`, ES skip field itu saja, dokumen tetap masuk. Catatan: hanya berlaku index **baru** (rollover/reindex utk index lama). Ini jaring pengaman — bukan pengganti aturan parser "jangan kirim string mentah ke field date/ip". Di-rollout fleet-wide 2026-06-20 (82 template).

### STANDARD: `total_fields.limit` 2000 di semua template (concern #186)

Setiap index template **WAJIB** punya `index.mapping.total_fields.limit` = `2000`. Default ES cuma **1000**; kalau kelewat → `Limit of total fields [1000] has been exceeded` → **dokumen ditolak** = log hilang.

Dua layout settings dipakai di repo, keduanya valid — ikuti layout file yang sudah ada, jangan reformat:

```json
// nested — "settings": { "index": { ... } }
"mapping.total_fields.limit": 2000,

// flat — "settings": { ... }
"index.mapping.total_fields.limit": 2000,
```

Kenapa 2000, bukan 20000: limit itu **plafon**, bukan alokasi — nol biaya sampai mendekat. Tapi tiap field hidup di **cluster state** (heap master node, di-broadcast ke semua node tiap mapping update). Plafon kelewat tinggi mengubah mode gagal dari **ditolak keras & lokal** (satu vendor, ketahuan langsung) jadi **degradasi diam-diam se-cluster** (`_field_caps` lambat → Kibana lemot, recovery lambat).

Vendor yang benar-benar nyentuh 2000 = **alarm parser bocor** (root `. = merge(...)` narik payload mentah), bukan alasan naikin angka. Perbaiki parser-nya. Pengecualian yang ada sekarang: `gcp-audit` = 3000 (`protoPayload` memang lebar).

Di-rollout fleet-wide 2026-09-15 (182 file dipatch, 206/206 template ter-cover).

### STANDARD: KV high-cardinality rescue fields (concern #181)

Allowlist KV parsers MUST filter parsed KV before any root merge: never use `. = merge(., _kv, deep: true)` with the full `parse_key_value()` result. Merge only allowlisted stable keys; preserve every remaining pair without creating dynamic root mappings:

```json
"unmapped_kv": { "type": "keyword", "index": false, "doc_values": false, "ignore_above": 32766 },
"unmapped_keys": { "type": "keyword" }
```

- `unmapped_kv` is serialized KV evidence for recovery; keep it non-indexed to avoid field explosion and noisy search.
- `unmapped_keys` is the searchable list of missed key names.
- Promote recurring keys by adding parser allowlist + ECS/raw mapping + explicit template mapping in the same change.

### DETECTION: boolean-typed fields = shattered KV (concern #183)

Cheapest mapping-explosion tripwire available. `parse_key_value()` assigns `true` to any
orphan token with no key/value separator, so a field typed `boolean` whose **name looks like
data** proves the value splitter over-matched.

Audit routine:

```bash
# via index pattern: filter the field list by type = boolean
# via API:
GET /cisco-ftd-*/_mapping
# then grep for '"type": "boolean"'
```

| Field name | Type | Verdict |
|------------|------|---------|
| `network.forwarded_ip` | boolean | legitimate, parser-owned flag |
| `ATK & Botol\PEMAKAIAN REAGENT MINI LAB LIQUID\...(A,B,C,D).xls` | boolean | shattered KV — a `FileName` value became a field name |
| `15. Permintaan Reagent` | boolean | same shatter, different fragment |

Trace back: phantom boolean from `parse_key_value()` itself → concern #142; delimiter rewrite
too greedy → concern #183's sibling #182.

The failure mode is **cumulative**: each new unique value mints new fields until
`index.mapping.total_fields.limit` (default 1000) is hit and ingest dies for the entire index.

Fix order (all three, in sequence):

1. Fix the parser — anchor the split on the vendor key label (#182).
2. Rollover the write index — template changes are not retroactive; live indices keep the polluted mapping.
3. Reindex only if the historical data must be clean.

Prevention: keep a closed parser allowlist with `unmapped_kv` / `unmapped_keys` rescue (#181). Never emit vendor-supplied keys as arbitrary index paths. Dynamic string mapping does not cap path growth.

### Array-of-object field/value pattern

For logs with arrays like:

```json
{
  "highlightedObjects": [
    { "field": "processCmd", "type": "command_line", "value": "powershell ..." },
    { "field": "processPid", "type": "process_id", "value": 33556 }
  ]
}
```

Do **not** rely only on:

```text
filters.highlightedObjects.field
filters.highlightedObjects.type
filters.highlightedObjects.value
```

because regular object arrays do not preserve per-object correlation during simple field queries. Preserve the raw parent during extraction, then create preferred helper output:

```text
highlighted.processCmd = "powershell ..."
highlighted.processPid = "33556"
```

Index template pattern:

```json
{
  "highlighted_fields": {
    "path_match": "highlighted.*",
    "mapping": {
      "ignore_above": 32766,
      "type": "keyword"
    },
    "match_mapping_type": "string"
  }
}
```

Default parser behavior should parse/preserve nested JSON first, extract helper fields, then place marked optional cleanup lines commented by default:

```vrl
# NESTED JSON PARENT CLEANUP — uncomment del() below if raw nested parent is not needed
# filters → rule.*, threat.*, highlighted.<field>
#del(.filters)
```

If the `#del(.parent)` line remains commented, keep/add index template mappings for that preserved raw nested parent. If raw subfields must be filterable, normalize raw leaf values in the parser to string/array-of-string/JSON-string, then map the leaf namespace as keyword:

```json
{
  "filters_fields": {
    "path_match": "filters.*",
    "mapping": {
      "ignore_above": 32766,
      "type": "keyword"
    },
    "match_mapping_type": "string"
  }
}
```

For raw parents that are useful only for inspection in `_source`, prefer:

```json
"filters": { "type": "object", "enabled": false }
```

This preserves the raw JSON in `_source` but prevents Elasticsearch/OpenSearch from indexing unstable subfields. If the raw parent is removed by uncommenting `del(.parent)`, remove stale raw nested mappings from the template.

Example for a filterable raw parent:

```json
{
  "detail_fields": {
    "path_match": "detail.*",
    "mapping": {
      "ignore_above": 32766,
      "type": "keyword"
    },
    "match_mapping_type": "string"
  }
}
```

Normalize `{field,type,value}` `value` leaves to string/JSON-string if mixed-type.

---

## Template Skeleton

> Mapping portability: dotted keys inside `properties` depend on Elasticsearch/OpenSearch version and `subobjects` behavior. Validate both legacy and composable bodies against the target cluster API. For cross-version portability, express ECS paths as nested `properties`; do not infer validity from repository prevalence alone.

This baseline is valid DevTools JSON. Normalize or retain high-variance raw data safely at the parser boundary. Keep only fields the parser can emit; add every field that must remain searchable after runtime shape review. `mapping.total_fields.limit` = `2000` is mandatory (concern #186); deviate only with a documented cardinality reason.

Do not use `"dynamic": false` at the mapping root in new or updated vendor templates. New strings map to `keyword`; explicit mappings still take precedence.

```json
PUT _template/{vendor}
{
  "order": 1,
  "index_patterns": ["{vendor}*"],
  "settings": {
    "index": {
      "mapping.total_fields.limit": 2000,
      "number_of_shards": "1",
      "number_of_replicas": "0",
      "refresh_interval": "5s"
    }
  },
  "mappings": {
    "dynamic_templates": [{"strings_as_keywords": {"match_mapping_type": "string", "mapping": {"type": "keyword", "ignore_above": 2048}}}],
    "date_detection": false,
    "properties": {
      "@timestamp": { "type": "date", "ignore_malformed": true },
      "timestamp": { "type": "date", "ignore_malformed": true },
      "event": {
        "properties": {
          "created": { "type": "date", "ignore_malformed": true },
          "dataset": { "type": "keyword" },
          "id": { "type": "keyword" },
          "original": { "type": "keyword", "ignore_above": 32766 },
          "severity": { "type": "integer" },
          "severity_class": { "type": "keyword" }
        }
      },
      "source": {
        "properties": {
          "ip": { "type": "ip", "ignore_malformed": true },
          "port": { "type": "integer" }
        }
      },
      "destination": {
        "properties": {
          "ip": { "type": "ip", "ignore_malformed": true },
          "port": { "type": "integer" }
        }
      },
      "parser_version": { "type": "keyword" },
      "office_hours_status": { "type": "keyword" },
      "type": { "type": "keyword" },
      "subtype": { "type": "keyword" },
      "index_name": { "type": "keyword" }
    }
  }
}
```

Keep explicit mappings for known fields. New non-string fields follow Elasticsearch inference; this rule does not coerce values.

---

## Mapping Profile Gate — run before choosing `dynamic`

MANDATORY when the parser preserves any raw subtree (`jsonPayload`, `filters`, `detail`, `data`, …).
"High-variance" is a measurement, not an impression. Measure it.

```bash
cat > /tmp/mapping-audit.py <<'EOF'
import json, collections, sys
root = sys.argv[1]                      # e.g. jsonPayload
types = collections.defaultdict(set)
def walk(o, p):
    if isinstance(o, dict):
        for k, v in o.items(): walk(v, f"{p}.{k}")
    elif isinstance(o, list):
        types[p].add("array")
        for v in o: walk(v, p)
    else:
        types[p].add(type(o).__name__)
for line in open("output.json"):
    e = json.loads(line)
    if root in e: walk(e[root], root)
print("distinct paths:", len(types))
conf = {k: sorted(v) for k, v in types.items() if len(v - {"array"}) > 1}
print("TYPE CONFLICTS:", conf or "none")
EOF
python3 /tmp/mapping-audit.py jsonPayload; rm /tmp/mapping-audit.py
```

Decision table — record the numbers in `FIELD-MAPPING.md`:

| Audit result | Profile |
|---|---|
| distinct paths ≤ ~50 **and** no type conflict | `dynamic_templates.strings_as_keywords`, **no** `"dynamic": false` |
| type conflict on a real path, or paths grow per-event (value-derived keys, KV shatter #182/#183) | Normalize conflicting paths; constrain output with a parser allowlist and raw rescue. Re-run audit before shipping. |
| unknown — audit not run | not a valid state; run the audit |

`{str, array}` on one path is **not** a conflict. Elasticsearch treats an array as multi-value of the
same type. Only `str` vs `int`/`object` counts.

Nested array-of-objects already `del()`-ed by the parser (#137/#171/#175) no longer counts against
the audit — the unsafe shape never reaches the mapper.

**Never ship root `mappings.dynamic: false`** in new or updated vendor templates. Object-level `dynamic: false` is allowed for documented raw subtrees: explicitly mapped children remain searchable; unknown descendants stay in `_source`. For a consistently object-shaped subtree with no searchable descendants, `enabled: false` keeps the entire subtree source-only. Record the exact paths, rationale, and new-index/rollover plan in `FIELD-MAPPING.md`. Keep both template variants aligned. Check active mappings and plan rollover: template changes do not modify existing indices.
