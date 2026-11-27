# VRL Parser Templates

> 📋 Full boilerplate templates for new parsers. Referenced by `/log-to-vrl` workflow.

## 📑 Section Index

> Navigasi hemat token (detail: `.ai/token-optimization.md` Part B). **Jangan baca file penuh (~12K token)** — grep nama template di bawah, baca satu template saja.

- CEF Template
- JSON Template
- KV Template (Key-Value)
- CSV Template
- **Primary-Only Syslog Template (GENERAL DEFAULT — single raw copy)** ← prefer this for syslog
- Syslog Templates (3-Tier Strategy — concern #102)
- Generic Syslog Template (Legacy)
- Shared Sections (4a-9) — WAJIB di semua parser (includes 7z catch-all for JSON parsers)

---

## CEF Template

```vrl
# =============================================================================
# {Vendor} {Product} CEF Parser
# Supports: {log types}
# Author: Narendra
# Version: 1.0
# Last Updated: {YYYY-MM-DD}
# Changelog: see changelog.md
# =============================================================================

# --- 1. SAVE ORIGINAL MESSAGE ---
original_msg = string!(.message)
.event.original = original_msg
.parser_version = "{VERSION}"

# Concerns #151/#152: sanitize only the parsing working copy; event.original stays exact.
_working_msg = replace(original_msg, r'\xEF\xBB\xBF', "")
_working_msg = replace(_working_msg, r'\x00', "")

# --- 2. PARSE CEF (Adapter Layer — concern #71) ---
# Format baru? Tambah layer di sini, jangan ganggu Section 3-9.
_parse_ok = false
parts = split(_working_msg, "CEF:", limit: 2)

# 2a: Format detection
if !contains(original_msg, "CEF:") {
    # ⚠️ Coba fragment handling dulu sebelum fail!
    # Lihat: vrl-syntax-rules.md → "Pattern: Fragment/Split Log Handling"
    .parse_error = "No CEF: marker in log"
    .parser_name = "{parser_name}"
    .index_name = "failed-parse"
}

# 2b: Header extraction — syslog_timestamp + syslog_ip + syslog_hostname (concern #107)
if !exists(.parse_error) {
    _header_raw = string!(parts[0])
    # Extract ALL syslog header fields: timestamp + IP + hostname
    _hdr_tokens = split(strip_whitespace(_header_raw), " ")
    for_each(_hdr_tokens) -> |_, _tok| {
        _ts = to_string(_tok)
        if _ts != "" {
            if contains(_ts, "T") && contains(_ts, ":") {
                # ISO 8601 timestamp token
                _syslog_ts, _sterr = parse_timestamp(_ts, "%Y-%m-%dT%H:%M:%S%:z")
                if _sterr == null {
                    .syslog_timestamp = _syslog_ts
                    .event.created = _syslog_ts    # concern #108 Phase 1
                    .timestamp = _syslog_ts
                }
            } else if !contains(_ts, ":") {
                if is_ipv4(_ts) {
                    .syslog_ip = _ts
                } else {
                    .syslog_hostname = _ts
                }
            }
        }
    }

    if length(parts) < 2 {
        .parse_error = "No CEF payload found after split"
        .parser_name = "{parser_name}"
        .index_name = "failed-parse"
    }
}

# 2c: Pre-processing — vendor quirks
if !exists(.parse_error) {
    _cef_body = replace(string!(parts[1]), r'^\s+', "")
    # Concern #89 (revised #60): QUOTE trailing empty key= (not strip!)
    _cef_body = replace(_cef_body, r'(\w+)=\s*$', "${1}=\"\"")
    # Concern #70: quote mid-stream empty values (3-pass for non-overlapping coverage)
    _cef_body = replace(_cef_body, r'(\w+)= (\w+=)', "$1=\"\" $2")
    _cef_body = replace(_cef_body, r'(\w+)= (\w+=)', "$1=\"\" $2")
    _cef_body = replace(_cef_body, r'(\w+)= (\w+=)', "$1=\"\" $2")
    cef_portion = "CEF:" + _cef_body

    # 2d: Primary parse
    parsed, err = parse_cef(cef_portion, translate_custom_fields: true)

    # 2e: Lenient fallbacks — most-specific to most-lenient
    # Fallback A: 6-header field inject (PAN-OS direct CEF, concern #60/#89)
    # if err != null { /* split |, inject empty Name, retry */ }
    # Fallback B: orphan csN — disable label translation (concern #70)
    if err != null {
        parsed, err = parse_cef(cef_portion, translate_custom_fields: false)
    }

    # 2f: Result handling
    if err != null {
        .parse_error = "CEF parse failed: " + to_string(err)
        .parser_name = "{parser_name}"
        .index_name = "failed-parse"
    } else {
        _parse_ok = true
        . = merge(., object(parsed), deep: true)
        .event.original = original_msg  # restore in case merge clobbered
    }
}

# --- 3. ECS MAPPINGS (flat — no deep nesting!) ---
if _parse_ok {
    # Standardized log type/subtype (REQUIRED for .type, CONDITIONAL for .subtype per #121)
    # concern #129: use string(.field) ?? "" after merge (not string!())
    _dev_class = ""
    if exists(.deviceEventClassId) { _dev_class = downcase(string(.deviceEventClassId) ?? "") }
    .type = _dev_class       # e.g. "traffic", "utm", "threat" — raw vendor log type

    # ⚠️ .subtype is OPTIONAL (concern #121): ONLY set if vendor field is a NATURAL sub-category.
    # CEF .name is often the rule/event name, NOT a subtype semantically. If vendor logs use
    # .name as event description → map to rule.name, NOT subtype. Verify in vendor docs first.
    # Examples where CEF .name IS subtype-like: PA Networks ("start"/"end"/"drop"), some F5 modules.
    # Examples where CEF .name is NOT subtype: most vendors (= event description → rule.name).
    # _cef_name = ""
    # if exists(.name) { _cef_name = string(.name) ?? "" }
    # .subtype = _cef_name

    # event.dataset — type-subtype format (concern #77, #148)
    # Set AFTER type/subtype routing. Use local vars to avoid E651.
    _type_val = if _dev_class != "" { _dev_class } else { "" }
    if exists(.subtype) && !is_nullish(.subtype) {
        _sub_val = downcase(string(.subtype) ?? "")
        .event.dataset = "{vendor}." + _type_val + "-" + _sub_val
    } else if _type_val != "" {
        .event.dataset = "{vendor}." + _type_val
    } else {
        .event.dataset = "{vendor}"
    }

    # Source
    if exists(.src) { .source.ip = .src }
    if exists(.dst) { .destination.ip = .dst }
    # ... map fields to ECS ...
    # .rule.name = ... (only if vendor provides event name field)

    # Keep vendor raw fields. ECS fields above are copies/enrichment, not renames.
    # Delete only runtime/helper/conflict fields and resolved CEF label residue (#179).
    # ⚠️ concern #131: NEVER del() translated custom field names!
    # policy_name, attack_type, geo_location, http_class_name etc. → KEEP at root as-is
    # del(.csN)/del(.csNLabel) only after label value was mapped to a named field.

    # --- 4. INDEX NAME ---
    .index_name = "{vendor}-" + .type

    # Vendor raw keys preserved with original naming/casing (concern #177 revised).
}

# --- 4a. RAW VENDOR FIELDS ---
# Preserve vendor raw fields with original names/casing; ECS mappings are copies.
# --- 4a–9: retain canonical headings; copy Shared Sections 4b–9 into generated parser. ---
```

---

## JSON Template

```vrl
# =============================================================================
# {Vendor} JSON Parser
# Supports: {API types}
# Author: Narendra
# Version: 1.0
# Last Updated: {YYYY-MM-DD}
# Changelog: see changelog.md
# =============================================================================

# --- 1. SAVE ORIGINAL MESSAGE ---
# Robust intake: pakai .message kalau ada & string; kalau event SUDAH objek JSON terurai (mis.
# http_server source / `vector vrl --input rawfile`) pakai encode_json(.). Menghindari abort
# `string!(.message)` saat .message tak ada + menghilangkan kewajiban wrap manual untuk test
# (concern #139 tetap dianjurkan agar test meniru bentuk produksi `.message`, tapi tak lagi wajib).
original_msg = ""
if exists(.message) && is_string(.message) { original_msg = string!(.message) } else { original_msg = encode_json(.) }
.event.original = original_msg
.parser_version = "{VERSION}"

# --- 2. PARSE JSON ---
# Concerns #119/#151/#152: sanitize only the parsing working copy; event.original stays exact.
# Required for Microsoft 365/Entra/Defender (literal \r\n inside JSON values).
_working_msg = replace(original_msg, r'\xEF\xBB\xBF', "")
_working_msg = replace(_working_msg, r'[\x00-\x1F]+', "")

parsed, err = parse_json(_working_msg)
if err != null {
    .parse_error = "JSON parse failed: " + to_string(err)
    .parser_name = "{parser_name}"
    .index_name = "failed-parse"
}

# 2a2 (concern #120): double-encode unwrap (some forwarders double-encode)
# Result of first parse_json is string → parse again to get object.
if err == null && is_string(parsed) {
    parsed, err = parse_json(string!(parsed))
    if err != null {
        .parse_error = "JSON double-encode unwrap failed: " + to_string(err)
        .parser_name = "{parser_name}"
        .index_name = "failed-parse"
    }
}

if err == null && !is_object(parsed) {
    .parse_error = "JSON payload must be an object"
    .parser_name = "{parser_name}"
    .index_name = "failed-parse"
}

_parse_ok = err == null && is_object(parsed)
if _parse_ok {
    # parse_json returns type "any" → object(parsed) is FALLIBLE. Coalesce with `?? {}` so it can
    # be passed inline to merge(). Do NOT use bare `object(parsed)` (E630 on Vector 0.54.0) and do
    # NOT use `object!(parsed)` (E620 risk on 0.36.0 strict). `?? {}` is safe on both versions.
    # (CEF/KV/syslog templates keep bare object() — their parse_* return an object type.)
    . = merge(., object(parsed) ?? {}, deep: true)
    .event.original = original_msg  # restore raw (concern #73 — merge can clobber)
}

# ╔══════════════════════════════════════════════════════════════════════════════╗
# ║ VARIANT: Collector Envelope → Pre-parsed Transport Object → JSON Body       ║
# ║ Use before format-specific parsing when outer `.message` itself is an       ║
# ║ encoded object. Keep collector metadata separately; set raw from `_input`.  ║
# ║ Inventory/copy every selected-inner header; inner values win collisions.    ║
# ╚══════════════════════════════════════════════════════════════════════════════╝
#
# _input = .
# _outer = .
# if !exists(.appname) && exists(.message) && is_string(.message) {
#     _embedded, _embedded_err = parse_json(.message)
#     if _embedded_err == null && is_object(_embedded) { _input = object!(_embedded) }
# }
# .event.original = encode_json(_input)
# # Copy selected-inner appname/facility/host/hostname/procid/port/severity/source_type/
# # timestamp/version when present; use collision-safe ECS/helpers. If inner and outer
# # disagree, inner wins; preserve outer only under distinct collector_* / log.* helpers.
# # Never set observer/source/header fields from outer collector metadata after selecting
# # an embedded transport object.
# _body = string(_input.message) ?? ""
# _body = replace(_body, r'\xEF\xBB\xBF', "")
# _body = replace(_body, r'\x00', "")
# _payload, _payload_err = parse_json(_body)
# if _payload_err == null && is_string(_payload) {
#     _payload, _payload_err = parse_json(string(_payload) ?? "")
# }
# # Stop after this known structural unwrap. Never recursively parse arbitrary vendor leaf strings.
# # Continue with object(_payload) ?? {}; support direct `_input` fixtures too.
#
# ╔══════════════════════════════════════════════════════════════════════════════╗
# ║ VARIANT: JSON-RPC / Webhook Envelope Unwrap                                ║
# ║ Use INSTEAD of plain merge above when vendor sends JSON-RPC 2.0 envelope:  ║
# ║ { "jsonrpc":"2.0", "method":"addEvents", "params": { "events": [...] } }   ║
# ║ Examples: Bitdefender GravityZone Push API, webhook-based EDR APIs          ║
# ╚══════════════════════════════════════════════════════════════════════════════╝
#
# if _parse_ok {
#     # Extract wrapper metadata (Vector http_server source fields)
#     _wrapper_source_type, _wst_err = get(parsed, ["source_type"])
#     if _wst_err == null && is_string(_wrapper_source_type) {
#         .source_type = to_string!(_wrapper_source_type)
#     }
#     _wrapper_ts, _wts_err = get(parsed, ["timestamp"])
#     if _wts_err == null && is_string(_wrapper_ts) {
#         _ingest_str = replace(to_string!(_wrapper_ts), "Z", "+0000")
#         _ingest_ts, _ing_err = parse_timestamp(_ingest_str, "%Y-%m-%dT%H:%M:%S%.f%z")
#         if _ing_err == null { .event.ingested = _ingest_ts }
#     }
#
#     # Extract first event from params.events[] (JSON-RPC unwrap)
#     _events, _ev_err = get(parsed, ["params", "events"])
#     if _ev_err == null && is_array(_events) {
#         _evt_arr = array!(_events)
#         if length(_evt_arr) > 0 {
#             _evt, _evt_get_err = get(_evt_arr, [0])
#             if _evt_get_err == null && is_object(_evt) {
#                 . = merge(., object!(_evt), deep: true)
#                 .event.original = original_msg
#             }
#         }
#     }
#     # Cleanup wrapper fields that may leak
#     del(.jsonrpc); del(.method); del(.params); del(.path); del(.id)
# }

# --- 3. ECS MAPPINGS ---
if _parse_ok {

    # Standardized log type (REQUIRED only when source emits a native type field).
    # NEVER fabricate static .type. Direct-copy the vendor field instead:
    # .type = string(.nativeType) ?? ""
    # ⚠️ .subtype OPTIONAL: only if API response has natural sub-category field.
    # Don't fabricate from boolean/service-name fields (concern #121).
    # Don't use severity as subtype (concern #135). Don't use .action as subtype (concern #128).
    # .subtype = "{subtype}"   # uncomment ONLY if vendor field is true sub-category
    # event.dataset — type-subtype format (concern #77, #148)
    _type_val = string(.type) ?? ""
    if exists(.subtype) && !is_nullish(.subtype) {
        _sub_val = string(.subtype) ?? ""
        .event.dataset = "{vendor}." + _type_val + "-" + _sub_val
    } else if _type_val != "" {
        .event.dataset = "{vendor}." + _type_val
    } else {
        .event.dataset = "{vendor}"
    }

    # ... map fields to ECS ...
    # .rule.name = ... (only if vendor provides event name field)

    # Timestamps (concern #67: ALWAYS replace Z with +0000, use %z)
    if exists(.createdAt) {
        _ts_str = replace(string(.createdAt) ?? "", "Z", "+0000")
        ts, ts_err = parse_timestamp(_ts_str, "%Y-%m-%dT%H:%M:%S%.f%z")
        if ts_err == null {
            .event.created = ts    # concern #108 Phase 1
            .timestamp = ts
        }
    }

    # Keep raw fields already mapped to ECS; delete only runtime/helper/conflict fields.

    # --- 4. INDEX NAME ---
    .index_name = "{vendor}-" + .type

    # --- 3z. (OPTIONAL) NESTED RAW RETENTION — concern #171 revised ---
    # Default: keep vendor nested objects/arrays as-is. Do NOT flatten/rename raw vendor keys.
    # ECS mapping above is copy/enrichment; vendor raw remains source-of-truth.
    # Only add explicit helper fields for mapping-unsafe or high-value nested data.
}

# --- 4a. RAW VENDOR FIELDS ---
# Preserve vendor raw fields with original names/casing; ECS mappings are copies.
# --- 4a–9: retain canonical headings; copy Shared Sections 4b–9 below INTO this parser. ---
# Do not leave this cross-reference in generated parsers. Preserve headings 4a, 4b, 4c, 5, 6, 7, 8, 9;
# an inapplicable block requires an explicit `# N/A:` comment. JSON Section 8 omits any
# syslog_timestamp override unless this parser actually extracts a syslog header (concern #121).
# JSON-over-syslog: only add syslog_timestamp check if parser actually extracts it from header
```

---

## KV Template (Key-Value)

> Untuk vendor yang kirim space-delimited atau URL-encoded `key=value` pairs (Sophos, F5 ASM KV, FortiGate KV).

```vrl
# =============================================================================
# {Vendor} KV Parser
# Supports: {log types}
# Author: Narendra
# Version: 1.0
# Last Updated: {YYYY-MM-DD}
# Changelog: see changelog.md
# =============================================================================

# --- 1. SAVE ORIGINAL MESSAGE ---
original_msg = string!(.message)
.event.original = original_msg
.parser_version = "{VERSION}"

# Concerns #151/#152: sanitize only the parsing working copy; event.original stays exact.
_working_msg = replace(original_msg, r'\xEF\xBB\xBF', "")
_working_msg = replace(_working_msg, r'\x00', "")

# --- 2. PARSE KV (Adapter Layer — concern #71) ---
_parse_ok = false

# 2a: Format detection
# KV biasanya tidak punya marker eksplisit. Cek apakah message mengandung "key=value".
if !match(_working_msg, r'\w+=\S+') {
    .parse_error = "No key=value pairs found"
    .parser_name = "{parser_name}"
    .index_name = "failed-parse"
}

# 2b: Header extraction — syslog_timestamp + syslog_ip + syslog_hostname (concern #107)
if !exists(.parse_error) {
    # If syslog-wrapped, extract header fields before KV body
    # Pattern: split at first key=value boundary, parse tokens from header
    # _header_match, _header_err = parse_regex(original_msg, r'^(?P<ts>\S+)\s+(?P<host>\S+)\s+')
    # if _header_err == null {
    #     _ts_str = string!(_header_match.ts)
    #     if contains(_ts_str, "T") && contains(_ts_str, ":") {
    #         _syslog_ts, _sterr = parse_timestamp(_ts_str, "%Y-%m-%dT%H:%M:%S%:z")
    #         if _sterr == null {
    #             .syslog_timestamp = _syslog_ts
    #             .event.created = _syslog_ts    # concern #108 Phase 1
    #             .timestamp = _syslog_ts
    #         }
    #     }
    #     _host_val = string!(_header_match.host)
    #     if is_ipv4(_host_val) { .syslog_ip = _host_val } else { .syslog_hostname = _host_val }
    # }
}

# 2c: Pre-processing — vendor quirks
if !exists(.parse_error) {
    _kv_body = _working_msg
    # Strip syslog header sebelum parse (kalau perlu)
    # _kv_body = replace(_kv_body, r'^\S+\s+\S+\s+\S+\s+', "")

    # 2d: Primary parse
    parsed, err = parse_key_value(_kv_body, key_value_delimiter: "=", field_delimiter: " ")

    # 2e: Lenient fallbacks
    # Fallback A: Beberapa vendor pakai delimiter beda (e.g. ";" atau ",")
    if err != null {
        parsed, err = parse_key_value(_kv_body, key_value_delimiter: "=", field_delimiter: ",")
    }
    # Fallback B: Whitespace dalam value (perlu trailing strip dulu)
    # if err != null { ... }

    # 2f: Result handling
    if err != null {
        .parsed_status = "failure"
        .parse_error = "KV parse failed: " + to_string(err)
        .parser_name = "{parser_name}"
        .index_name = "failed-parse"
    } else {
        # parse_key_value produces booleans only for malformed bare tokens.
        # Reject corruption; do not silently index a partially shifted event.
        _kv_clean = compact(map_values(object(parsed)) -> |value| { if is_boolean(value) { null } else { value } })
        if length(_kv_clean) != length(object(parsed)) {
            .parsed_status = "failure"
            .parse_error = "KV parse rejected: malformed bare tokens"
            .parser_name = "{parser_name}"
            .index_name = "failed-parse"
        } else {
            _parse_ok = true

            # Closed-profile KV standard (concern #181): FortiGate KV pattern.
            # Fill with vendor-specific bounded root keys; unknown keys go to rescue fields, not dynamic root.
            _allowed_keys = [
                # "type", "subtype", "src_ip", "dst_ip", ...
            ]
            _kv_allowed = filter(_kv_clean) -> |key, _value| { includes(_allowed_keys, key) }
            _kv_unmapped = filter(_kv_clean) -> |key, _value| { !includes(_allowed_keys, key) }
            if length(_kv_unmapped) > 0 {
                .unmapped_kv = encode_json(_kv_unmapped)
                .unmapped_keys = keys(_kv_unmapped)
            }
            . = merge(., _kv_allowed, deep: true)
            .event.original = original_msg
        }
    }
}

# --- 3. ECS MAPPINGS (flat — no deep nesting!) ---
if _parse_ok {
    # Standardized log type (REQUIRED) + subtype (CONDITIONAL per #121)
    # concern #129: use string(.field) ?? "" after merge (not string!())
    if exists(.type) { .type = downcase(string(.type) ?? "") } else { .type = "event" }

    # ⚠️ .subtype OPTIONAL (concern #121, #128): only if vendor has a NATURAL sub-category field.
    # `.action` is event verb (concern #128) → belongs to event.action or rule.name, NOT subtype.
    # Comment out below unless vendor explicitly has subtype/category field separate from action.
    # if exists(.subtype) { .subtype = string(.subtype) ?? "" }   # ONLY if raw KV has .subtype

    # event.dataset — type-subtype format (concern #77, #148)
    _type_val = string(.type) ?? ""
    if exists(.subtype) && !is_nullish(.subtype) {
        _sub_val = string(.subtype) ?? ""
        .event.dataset = "{vendor}." + _type_val + "-" + _sub_val
    } else if _type_val != "" {
        .event.dataset = "{vendor}." + _type_val
    } else {
        .event.dataset = "{vendor}"
    }

    # Source/destination — copy raw to ECS; keep vendor raw fields
    if exists(.src_ip) { .source.ip = .src_ip }
    if exists(.dst_ip) { .destination.ip = .dst_ip }
    if exists(.src_port) { .source.port = to_int!(.src_port) }
    if exists(.dst_port) { .destination.port = to_int!(.dst_port) }
    # ... copy fields to ECS, keep vendor raw

    # rule.name (REQUIRED!)
    if exists(.rule_name) { .rule.name = .rule_name }

    # --- 4. INDEX NAME ---
    .index_name = "{vendor}-" + .type

    # Vendor raw keys preserved with original naming/casing (concern #177 revised).
    # Closed KV profile keeps only allowlisted root keys; missed keys stay in unmapped_kv/unmapped_keys (concern #181).
}

# --- 4a. RAW VENDOR FIELDS ---
# Preserve vendor raw fields with original names/casing; ECS mappings are copies.
# --- 4a–9: retain canonical headings; copy Shared Sections 4b–9 into generated parser. ---
```

---

## CSV Template

> Untuk vendor yang kirim CSV payload (PAN-OS CSV, dll). Sering wrapped di syslog envelope.

```vrl
# =============================================================================
# {Vendor} CSV Parser
# Supports: {log types}
# Author: Narendra
# Version: 1.0
# Last Updated: {YYYY-MM-DD}
# Changelog: see changelog.md
# =============================================================================

# --- 1. SAVE ORIGINAL MESSAGE ---
original_msg = string!(.message)
.event.original = original_msg
.parser_version = "{VERSION}"

# Concerns #151/#152: sanitize only the parsing working copy; event.original stays exact.
_working_msg = replace(original_msg, r'\xEF\xBB\xBF', "")
_working_msg = replace(_working_msg, r'\x00', "")

# --- 2. PARSE SYSLOG ENVELOPE + CSV PAYLOAD (Adapter Layer — concern #71) ---
_parse_ok = false

# 2a: Split syslog header from CSV payload (typical: "TS HOST TAG <csv...>")
syslog_parts = split(_working_msg, " ", limit: 4)

if length(syslog_parts) >= 4 {
    # 2b: Header extraction (concern #107)
    _ts_raw = string!(syslog_parts[0])
    _ts, _ts_err = parse_timestamp(_ts_raw, "%Y-%m-%dT%H:%M:%S%z")
    if _ts_err == null {
        .syslog_timestamp = _ts
        .event.created = _ts          # concern #108 Phase 1
        .timestamp = .event.created
    }

    _host_val = string!(syslog_parts[1])
    if is_ipv4(_host_val) {
        .syslog_ip = _host_val
        .observer.ip = [_host_val]
    } else {
        .syslog_hostname = _host_val
    }

    _dev_hostname = string!(syslog_parts[2])
    if !exists(.observer.hostname) { .observer.hostname = _dev_hostname }

    # 2c: Parse CSV payload (parse_csv handles quoted commas in values)
    csv_payload = string!(syslog_parts[3])
    csv_fields, _csv_err = parse_csv(csv_payload)

    # 2f: Result handling
    if _csv_err != null {
        .parse_error = "CSV parse failed: " + to_string(_csv_err)
        .parser_name = "{parser_name}"
        .index_name = "failed-parse"
    } else {
        _parse_ok = true
        _num_fields = length(csv_fields)

        # ⚠️ concern #132: parse_csv() returns [any] → to_string!(_v) WITH ! is REQUIRED
        # (different from split() which returns [string])

        # --- Common CSV positional fields (vendor-specific layout) ---
        # Document each position in FIELD-MAPPING.md
        if _num_fields > 2 { .observer.serial_number = string!(csv_fields[2]) }

        _log_type = ""
        if _num_fields > 3 { _log_type = downcase(string!(csv_fields[3])) }
        .type = _log_type

        # ⚠️ .subtype CONDITIONAL (concern #121): only if csv_fields[4] is documented as
        # subtype/category in vendor docs. If position[4] is action/severity → don't map here.
        # Verify per vendor: PAN-OS CSV → position 4 = subtype (start/end/drop). Other vendors → verify.
        if _num_fields > 4 { .subtype = string!(csv_fields[4]) }
    }
}

# --- 3. ECS MAPPINGS (per log type, positional access) ---
if _parse_ok {

    # Per log-type field positions (use if/else if chain)
    if .type == "traffic" {
        # if _num_fields > N { .source.ip = string!(csv_fields[N]) }
        # ...
    } else if .type == "threat" {
        # ...
    }

    # event.dataset — type-subtype format (concern #77, #148)
    _type_val = to_string(.type ?? "")
    if _type_val != "" {
        .event.dataset = "{vendor}." + _type_val
    } else {
        .event.dataset = "{vendor}"
    }

    # --- 4. INDEX NAME ---
    .index_name = "{vendor}-" + to_string(.type ?? "event")
}

# --- 4a. RAW VENDOR FIELDS ---
# Preserve vendor raw fields with original names/casing; ECS mappings are copies.
# --- REQUIRED: retain canonical Sections 4a–9; copy Shared Sections 4b–9 below ---
# CSV parser completion gate: retain every canonical heading; use `# N/A: <source-schema reason>`
# inside a nonapplicable block.
# [ ] 4b severity routing/normalizer when source emits severity; otherwise N/A
# [ ] 4c compact() after ECS mappings
# [ ] 5 ECS defaults + source/destination IP validation
# [ ] 6 CSV comment only: no JSON boolean conversion
# [ ] 7 Vector host/file wrapper cleanup
# [ ] 8 @timestamp = now() + type-guarded authoritative timestamp override
# [ ] 9 office-hours type guard
```

> 📋 Reference implementation: `vrl-parsers/paloalto/paloalto-csv.vrl` (PAN-OS CSV parser, supports CONFIG/GLOBALPROTECT/SYSTEM/THREAT/TRAFFIC subtypes).

---

## Primary-Only Syslog Template (GENERAL DEFAULT — single raw copy)

> ⭐ **DEFAULT untuk syslog.** Map ECS hanya ke primary fields. Preserve full header + body once in `.event.original`; delete `.message` after capture. Add extraction only for fields needed for aggregation/filtering/visualization.
>
> 📄 **File acuan: [`.ai/reference/_TEMPLATE-syslog.vrl`](_TEMPLATE-syslog.vrl)** — copy → ganti 2 zona `EDIT HERE` (① header regex, ② vendor identity + index). Reference implementation: [`vrl-parsers/cisco-ftd/cisco-ftd-syslog.vrl`](../../vrl-parsers/cisco-ftd/cisco-ftd-syslog.vrl) (v1.6).

### Prinsip

| Aspek | Aturan |
|---|---|
| **ECS yang di-map** | Hanya PRIMARY: `observer.*`, `event.severity`/`severity_class`, `@timestamp`/`timestamp`/`syslog_timestamp`/`event.created`, `log.syslog.priority`. (+ 5-tuple `source/destination.ip/port` + `event.action` **kalau trivial tersedia** di body) |
| **Sisa body** | Tetap tersedia dalam `.event.original`; jangan duplikasi ke `.message`, `body_raw`, atau `rule.name`. |
| **Severity** | Header vendor tag (`%FTD-SEV-`) diutamakan; fallback ke PRI (`severity = PRI mod 8`). Jalan walau header gagal. |
| **Raw preservation** | `.event.original` WAJIB disimpan di success + failure; traffic-only boleh menghapus setelah parsing lengkap dengan approval + trade-off terdokumentasi. |
| **Routing** | Default `{vendor}`; finite native type/module route optional; large catalogs use bounded groups; unclassified `{vendor}-other`; header failure `failed-parse`. |
| **Fork point** | 2 blok bertanda `EDIT HERE`: ① header regex, ② vendor/product/default route. Sisanya boilerplate generic. |
| **Kapan naik tier** | Butuh field tertentu buat agregasi/visualisasi → tambah branch ekstraksi (lihat 3-tier di bawah), JANGAN deep-parse semua sekaligus. |

> Header regex generic + 3 pola siap-pakai (ISO appliance relay/direct, RFC 5424, RFC 3164 BSD) ada di komentar `EDIT HERE ①` dalam file template. Severity fallback PRI bikin template robust ke syslog tanpa vendor tag.

---

## Syslog Templates (3-Tier Strategy — concern #102)

> ⚠️ **Pre-generation assessment WAJIB** (concern #102): cek header format + body structure SEBELUM pilih template. Tier salah = parser ga maintainable. **Mulai dari Primary-Only di atas**; tier ini buat kasus yang butuh promote field lebih banyak.
>
> ⚠️ **Timezone**: BSD syslog tidak punya timezone info → pakai concern #58 (system-TZ-independent parsing).

### Decision Tree

```
Body sample 5-10 logs → cek struktur:
│
├─ Konsisten KV/JSON/CEF inline    → TIER 1 (split-by-pattern)
├─ Free-form, beda per event type  → TIER 2 (regex chain)
└─ Random/unknown vendor docs      → TIER 3 (header + body_raw)
```

---

### Tier 1 — Structured Body (KV/JSON/CEF inline)

> Untuk body dengan konsisten structure: `[k:v]`, `k=v`, JSON inline, atau CEF inline.
> Contoh: Sequis BA web filter, Aruba WLC, Postfix structured.

```vrl
# =============================================================================
# {Vendor} Syslog Parser — Tier 1 (Structured Body)
# =============================================================================

# --- 1. SAVE ORIGINAL MESSAGE ---
original_msg = string!(.message)
.event.original = original_msg
.parser_version = "{VERSION}"

# --- 2. PARSE SYSLOG (Adapter Layer) ---
_parse_ok = false
# Concerns #151/#152: sanitize only the parsing working copy; event.original stays exact.
_working_msg = replace(original_msg, r'\xEF\xBB\xBF', "")
_working_msg = replace(_working_msg, r'\x00', "")

# 2a: Header extraction (uniform format)
_p, _e = parse_regex(_working_msg,
    r'^(?P<ts>\S+)\s+(?P<ip>\S+)\s+(?P<host>\S+)\s+(?P<tag>[^:\[]+)(?:\[(?P<pid>\d+)\])?:\s+(?P<body>.+)$')

if _e != null {
    # concern #125 REVISED: header fail = format mismatch / misrouted log
    .parsed_status = "failure"
    .parse_error = "Header regex failed"
    .parser_name = "{parser_name}"
    .index_name = "failed-parse"
} else {
    # Header fields (concern #129: parse_regex captures typed on 0.36.0)
    _ip = string(_p.ip) ?? ""
    if is_ipv4(_ip) { .observer.ip = [_ip] }
    .observer.hostname = string(_p.host) ?? ""
    .app_tag = string(_p.tag) ?? ""

    # Timestamp (ISO 8601 with TZ)
    _ts_str = string(_p.ts) ?? ""
    _ts, _ts_err = parse_timestamp(_ts_str, "%Y-%m-%dT%H:%M:%S%:z")
    if _ts_err == null {
        .syslog_timestamp = _ts
        .event.created = _ts    # concern #108 Phase 1
        .timestamp = _ts
    }

    _body = string(_p.body) ?? ""

    # 2d: Parse body — Tier 1 strategy (CHOOSE ONE based on body format)

    # Option A: [key:value] format (Sequis BA-style)
    _pairs = split(replace(_body, r'^\[|\]\s*$', ""), "] [")
    _kv = {}
    for_each(_pairs) -> |_, p| {
        _ps = to_string(p)
        _parts = split(_ps, ":", limit: 2)
        if length(_parts) == 2 {
            _k = string!(_parts[0])
            _v = string!(_parts[1])
            _kv = set!(_kv, [_k], _v)
        }
    }
    . = merge(., _kv, deep: true)
    .event.original = original_msg
    _parse_ok = true

    # Option B: key=value format
    # _kv_parsed, _kv_err = parse_key_value(_body)
    # if _kv_err == null { . = merge(., object(_kv_parsed), deep: true); _parse_ok = true }

    # Option C: JSON inline
    # _json_parsed, _json_err = parse_json(_body)
    # if _json_err == null { . = merge(., object(_json_parsed), deep: true); _parse_ok = true }
}

# --- 3. ECS MAPPINGS (direct copy) ---
if _parse_ok {

    # Direct field copies (no manual interpretation per concern #87)
    if exists(.host_ip) { .source.ip = .host_ip }
    if exists(.dst_ip) { .destination.ip = .dst_ip }
    if exists(.src_port) { .source.port = to_int!(.src_port) }
    if exists(.serv_port) { .destination.port = to_int!(.serv_port) }
    if exists(.user) { .user.name = .user }
    if exists(.url) { .url.full = .url }
    if exists(.app) { .network.application = .app }
    if exists(.net_action) { .event.action = .net_action }
    if exists(.log_type) { .type = .log_type }
    if exists(.urllog_type) { .subtype = .urllog_type }

    # Use record_time as event time if present (more accurate than syslog ts)
    if exists(.record_time) {
        _rt_str = string(del(.record_time)) ?? ""
        _rt, _rt_err = parse_timestamp(_rt_str, "%Y-%m-%d %H:%M:%S")
        if _rt_err == null {
            .event.created = _rt    # concern #108: device time overrides
            .timestamp = _rt
        }
    }

    # event.dataset — type-subtype format (concern #77, #148)
    _type_val = to_string(.type ?? "")
    if exists(.subtype) && !is_nullish(.subtype) {
        _sub_val = to_string(.subtype ?? "")
        .event.dataset = "{vendor}." + _type_val + "-" + _sub_val
    } else if _type_val != "" {
        .event.dataset = "{vendor}." + _type_val
    } else {
        .event.dataset = "{vendor}"
    }
    .index_name = "{vendor}"
    .parsed_status = "success"
}

# --- 4a. RAW VENDOR FIELDS ---
# Preserve vendor raw fields with original names/casing; ECS mappings are copies.
# --- 4a–9: retain canonical headings; copy Shared Sections 4b–9 into generated parser. ---
```

---

### Tier 2 — Free-Form Body (Regex Chain)

> Untuk body free-form dengan known patterns per event type.
> Contoh: IronPort, sshd, named (BIND), Postfix unstructured, Cisco IOS.

```vrl
# =============================================================================
# {Vendor} Syslog Parser — Tier 2 (Regex Chain per Event Type)
# =============================================================================

# --- 1. SAVE ORIGINAL MESSAGE ---
original_msg = string!(.message)
.event.original = original_msg
.parser_version = "{VERSION}"

# Concerns #151/#152: sanitize only the parsing working copy; event.original stays exact.
_working_msg = replace(original_msg, r'\xEF\xBB\xBF', "")
_working_msg = replace(_working_msg, r'\x00', "")

# --- 2. PARSE SYSLOG ---
_parse_ok = false

# 2a: Header extraction
_p, _e = parse_regex(_working_msg,
    r'^(?P<ts>\S+)\s+(?P<ip>\S+)\s+(?P<host>\S+)\s+(?P<tag>[^:]+):\s+(?P<sev>\w+):\s+(?P<body>.+)$')

if _e == null {
    # concern #129: parse_regex captures typed on 0.36.0 — use string() ?? pattern
    _ip = string(_p.ip) ?? ""
    if is_ipv4(_ip) { .observer.ip = [_ip] }
    .observer.hostname = string(_p.host) ?? ""

    _ts_str = string(_p.ts) ?? ""
    _ts, _ts_err = parse_timestamp(_ts_str, "%Y-%m-%dT%H:%M:%S%:z")
    if _ts_err == null {
        .syslog_timestamp = _ts
        .event.created = _ts    # concern #108 Phase 1
        .timestamp = _ts
    }

    _sev_raw = string(_p.sev) ?? ""
    .log.level = downcase(_sev_raw)

    _body = string(_p.body) ?? ""
    _parse_ok = true

    # 2d-2f: REGEX CHAIN (first match wins, guard with !exists(.rule.name))

    # Pattern 1: Connection opened
    _m1, _e1 = parse_regex(_body, r'^New SMTP DCID (?P<dcid>\d+) interface (?P<ip>\S+) address (?P<dst>\S+) port (?P<port>\d+)')
    if _e1 == null {
        .event.action = "smtp_connection_open"
        .rule.name = "New SMTP Connection"
        # concern #129: parse_regex captures are typed string on 0.36.0
        .source.ip = string(_m1.ip) ?? ""
        .destination.ip = string(_m1.dst) ?? ""
        .destination.port = to_int(string(_m1.port) ?? "0") ?? 0
    }

    # Pattern 2: Delivery start
    if !exists(.rule.name) {
        _m2, _e2 = parse_regex(_body, r'^Delivery start DCID (?P<dcid>\d+) MID (?P<mid>\d+)')
        if _e2 == null {
            .event.action = "delivery_start"
            .rule.name = "Delivery Start"
            .mid = string(_m2.mid) ?? ""
        }
    }

    # ... add more patterns as needed (10-20 typical for free-form vendors)

    # Fallback: body unmatched but header OK (concerns #125/#146)
    # event.original already preserves the full raw log. Do not duplicate body or fabricate rule.name.
    if !exists(.rule.name) {
        .parsed_status = "failure"
        .parse_error = "Body regex did not match"
        .index_name = "{vendor}-other"
        .event.dataset = "{vendor}"
    }
}

# --- 3. ECS MAPPINGS continue, Section 4-9 ... ---
```

#### ⚠️ Explicit body-fail soft path (concern #164, 2026-05-30)

Treat body-regex failure as a **soft failure**. Use a **`_body_parsed` flag** to prevent the trailing `.parsed_status = "success"` from overwriting the failure status:

```vrl
# --- 2. PARSE SYSLOG ---
_parse_ok = false
_body_parsed = false           # ← extra flag for body-stage status

# 2a: Header parse
_p, _e = parse_regex(original_msg, r'<header-pattern>')
if _e != null {
    # Hard fail (concern #125): format totally unrecognized
    .parsed_status = "failure"
    .parse_error = "Header regex failed"
    .parser_name = "{parser_name}"
    .index_name = "failed-parse"
} else {
    _parse_ok = true
    # ... extract header fields ...

    # 2b: Body parse
    _body_m, _body_e = parse_regex(_body, r'<body-pattern>')
    if _body_e == null {
        _body_parsed = true     # ← set true ONLY on body success
        # ... extract body fields ...
    } else {
        # Soft fail (concern #125): header OK, body unrecognized
        # Header data already extracted above. DO NOT set index_name to failed-parse.
        .parse_error = "Body regex did not match"
    }
}

# --- 3. ECS MAPPINGS ---
if _parse_ok {
    # ECS mappings derived from header (always safe to set)
    # ... type/subtype from vendor data ...

    if _body_parsed {
        .index_name = "{vendor}" # flat success default; bounded typed/grouped route is optional
        .parsed_status = "success"
    } else {
        .index_name = "{vendor}-other"
        .event.dataset = "{vendor}"
        .parsed_status = "failure"
        # .parse_error already set in the body-fail branch above
    }
}
```

**Two valid patterns for soft-fail body** (pick one — don't mix):

| Pattern | Mechanism | Used by |
|---|---|---|
| **A. `_body_parsed` flag** | Track body-stage success separately; gate `.parsed_status = "success"` | cisco-ios v2.0 |
| **B. `&& !exists(.parse_error)` gate** | Body-fail sets `.parse_error` early; Section 3 gates on `!exists(.parse_error)` | ezeelogin, linux |

Body-as-`rule.name` is forbidden: it fabricates rule semantics and duplicates content already retained in `.event.original` (concern #146).

**Anti-pattern (the bug)**: explicit body-fail sets `.parsed_status = "failure"` inside header-OK branch, but Section 3 has unconditional `.parsed_status = "success"` → overwrites the failure status, plus `.index_name` may not be set in the body-fail branch → log misroutes. Fix by adopting pattern A or B.

---

### Tier 3 — Unstructured / Unknown Vendor

> Untuk body completely random / vendor docs unavailable.
> Strategy: parse header, save body raw, best-effort extract.

```vrl
# =============================================================================
# {Vendor} Syslog Parser — Tier 3 (Header + Body Raw)
# =============================================================================

# --- 1. SAVE ORIGINAL MESSAGE ---
original_msg = string!(.message)
.event.original = original_msg
.parser_version = "{VERSION}"

# Concerns #151/#152: sanitize only the parsing working copy; event.original stays exact.
_working_msg = replace(original_msg, r'\xEF\xBB\xBF', "")
_working_msg = replace(_working_msg, r'\x00', "")

# --- 2. PARSE HEADER ONLY ---
_parse_ok = false

_p, _e = parse_regex(_working_msg,
    r'^(?P<ts>\S+)\s+(?P<ip>\S+)\s+(?P<host>\S+)\s+(?P<rest>.+)$')

if _e == null {
    # concern #129: parse_regex captures typed on 0.36.0
    _ip = string(_p.ip) ?? ""
    if is_ipv4(_ip) { .observer.ip = [_ip] }
    .observer.hostname = string(_p.host) ?? ""

    _ts, _ts_err = parse_timestamp(string(_p.ts) ?? "", "%Y-%m-%dT%H:%M:%S%:z")
    if _ts_err == null {
        .syslog_timestamp = _ts
        .event.created = _ts    # concern #108 Phase 1
        .timestamp = _ts
    }

    # concern #146: no body_raw — event.original already preserves full raw log
    # concern #125: no rule.name in failure path — use parsed_status for signaling
    .parsed_status = "failure"
    .parse_error = "Body unstructured"

    # Best-effort field extraction (lenient regex)
    _body = string(_p.rest) ?? ""

    # Try extract IP if mentioned
    _ip_m, _ie = parse_regex(_body, r'(?P<ip>\d+\.\d+\.\d+\.\d+)')
    if _ie == null {
        _extracted_ip = string(_ip_m.ip) ?? ""
        if is_ipv4(_extracted_ip) && !exists(.source.ip) {
            .source.ip = _extracted_ip
        }
    }

    # Try extract user/account keyword
    _user_m, _ue = parse_regex(_body, r'(?:user|account)[=:\s]+(?P<u>\S+)')
    if _ue == null { .user.name = string(_user_m.u) ?? "" }

    # Generic Tier 3 routing — no vendor classification field available.
    # .type NOT SET — don't invent (concern #87). If vendor docs become available,
    # upgrade to Tier 2 and set .type from vendor's native field.
    .event.dataset = "{vendor}"   # bare — no type/subtype available
    .index_name = "{vendor}-other"
}

# --- 4a. RAW VENDOR FIELDS ---
# Preserve vendor raw fields with original names/casing; ECS mappings are copies.
# --- 4a–9: retain canonical headings; copy Shared Sections 4b–9 into generated parser. ---
```

---

## Generic Syslog Template (Legacy — use 3-tier above for new parsers)

> Untuk vendor yang kirim free-form syslog dengan structured tail (Aruba, network appliances).
> ⚠️ **Timezone**: BSD syslog tidak punya timezone info → pakai concern #58 (system-TZ-independent parsing).

```vrl
# =============================================================================
# {Vendor} Syslog Parser
# Supports: {log types}
# Author: Narendra
# Version: 1.0
# Last Updated: {YYYY-MM-DD}
# Changelog: see changelog.md
# =============================================================================

# --- 1. SAVE ORIGINAL MESSAGE ---
original_msg = string!(.message)
.event.original = original_msg
.parser_version = "{VERSION}"

# Concerns #151/#152: sanitize only the parsing working copy; event.original stays exact.
_working_msg = replace(original_msg, r'\xEF\xBB\xBF', "")
_working_msg = replace(_working_msg, r'\x00', "")

# --- 2. PARSE SYSLOG (Adapter Layer — concern #71) ---
_parse_ok = false

# 2a: Format detection (BSD vs RFC 5424)
# BSD: "<PRI>Mon DD HH:MM:SS HOST PROC[PID]: MSG"
# RFC 5424: "<PRI>VERSION TIMESTAMP HOST APP-NAME PROCID MSGID STRUCTURED-DATA MSG"
_is_rfc5424 = match(_working_msg, r'^<\d+>\d ')
_is_bsd = match(_working_msg, r'^<\d+>\w{3} ')

if !_is_rfc5424 && !_is_bsd {
    # concern #125 REVISED: header fail = format mismatch / misrouted log
    .parsed_status = "failure"
    .parse_error = "Not a valid syslog message"
    .parser_name = "{parser_name}"
    .index_name = "failed-parse"
}

# 2b: Header extraction — syslog_timestamp + syslog_ip/syslog_hostname (concern #107)
if !exists(.parse_error) {
    parsed, err = parse_syslog(original_msg)

    # 2c-2e: parse_syslog handles most quirks internally
    # Fallback: regex-based parse for non-standard formats
    if err != null {
        # Fallback: extract via regex
        _re_match, _re_err = parse_regex(original_msg, r'<(?P<pri>\d+)>(?P<ts>\w{3} \d+ \d+:\d+:\d+) (?P<host>\S+) (?P<proc>\S+): (?P<msg>.*)')
        if _re_err == null {
            parsed = _re_match
            err = null
        }
    }

    # 2f: Result handling
    if err != null {
        # concern #125 REVISED: parse_syslog fail = format mismatch / misrouted log
        .parsed_status = "failure"
        .parse_error = "Syslog parse failed"
        .parser_name = "{parser_name}"
        .index_name = "failed-parse"
    } else {
        _parse_ok = true
        # Preserve syslog header timestamp before merge (concern #107/#108)
        if exists(parsed.timestamp) {
            .syslog_timestamp = parsed.timestamp
            .event.created = parsed.timestamp    # concern #108 Phase 1
            .timestamp = parsed.timestamp
        }
        . = merge(., object(parsed), deep: true)
        .event.original = original_msg
    }
}

# --- 3. ECS MAPPINGS ---
if _parse_ok {
    # Timestamp — concern #58: BSD syslog tanpa TZ → manual handling
    # if exists(.timestamp) {
    #     _ts_str = to_string!(.timestamp) + " +0000"
    #     _ts, _ts_err = parse_timestamp(_ts_str, "%Y-%m-%dT%H:%M:%S%z")
    #     # Subtract device timezone offset (e.g. UTC+7 = 25200s)
    #     if _ts_err == null { .timestamp = _ts - 25200 }
    # }

    # Standardized log type — ONLY from vendor native field (concern #87)
    # .appname from parse_syslog = process name, MAY be usable as .type for some vendors
    if exists(.appname) { .type = downcase(string(del(.appname)) ?? "") }

    # event.dataset — type-subtype format (concern #77, #148)
    _type_val = string(.type) ?? ""
    if _type_val != "" {
        .event.dataset = "{vendor}." + _type_val
    } else {
        .event.dataset = "{vendor}"
    }

    # Source/destination from MSG body — parse manual atau regex
    # _msg = string(.message) ?? ""  # concern #129: post-merge
    # _ip_match, _ip_err = parse_regex(_msg, r'src=(?P<src>\S+)')
    # if _ip_err == null { .source.ip = string(_ip_match.src) ?? "" }

    # Hostname → observer.hostname (concern #35)
    if exists(.hostname) {
        _hn = string(del(.hostname)) ?? ""
        if is_ipv4(_hn) {
            if !exists(.observer.ip) { .observer.ip = [_hn] }
        } else {
            if !exists(.observer.hostname) { .observer.hostname = _hn }
        }
    }

    # rule.name (REQUIRED!) — biasanya dari procname atau msgid
    if exists(.procname) { .rule.name = string(del(.procname)) ?? "" }

    # --- 4. INDEX NAME (concern #125: flat vendor name) ---
    .index_name = "{vendor}"
    .parsed_status = "success"

    # Vendor raw keys preserved with original naming/casing (concern #177 revised).
}

# --- 4a. RAW VENDOR FIELDS ---
# Preserve vendor raw fields with original names/casing; ECS mappings are copies.
# --- 4a–9: retain canonical headings; copy Shared Sections 4b–9 into generated parser. ---
```

---

## Shared Sections (4a-9) — WAJIB di semua parser

**Generated-parser contract:** Copy applicable blocks into every parser, retaining the numbered
headings exactly. A heading is necessary, not sufficient; an empty applicable block fails review. For an
inapplicable block, retain its heading with a concise `# N/A: <source-schema reason>` comment.
Do not replace implementation with “see Shared Sections”, do not reorder shared operations, and
do not merge two headings into an unlabelled block. Section 6 defaults to N/A for native values. KV may prevent phantom booleans at the KV decoder boundary.

**First-draft verification:**

- Section 3: list supported source-to-ECS mappings before coding; assert actual promoted values, not merely raw retention. Keep vendor identifiers such as RADIUS NAS-Port out of transport ports. For segmented syslog, assert initial, continuation, and orphan lines independently; never inherit missing fields across lines in a stateless parser.
- Routing: label the decision separately from extraction. Assert valid, header-invalid, and (when applicable) header-valid/body-invalid inputs against their expected bounded routes and error metadata.
- Sections 5, 7–9: assert required defaults on success and failure, valid observed endpoints surviving defaults, exact raw fidelity, scalar collector wrapper handling without replacing selected inner metadata, and office-hours clock/fallback and boundary behavior per the applicable contract. Do not compact away meaningful empty vendor values.
- Check emitted field paths and types against both proposed index templates, including error and wrapper paths. Use positive and negative fixtures; if strict coverage cannot decode the format, independently compare extracted attributes (including repeats and escapes) with expected fixture values. Record remaining gaps as blocked, not PASS.


```vrl
# --- 4b. SMART SEVERITY ROUTING (concern #54 + #87 + #91: type-safe, spec-based) ---
# Vendor numeric → event.severity (integer) + event.severity_class (keyword via official spec)
# Vendor text → event.severity_class (keyword direct), then normalize known aliases/casing
# JANGAN convert TANPA official spec reference!
if exists(.severity) {
    _sev_int, _sev_err = to_int(.severity)
    if _sev_err == null {
        .event.severity = _sev_int           # numeric → event.severity (integer)
        # Official spec class lookup (concern #91) — choose ONE per format:
        # CEF (ArcSight): 0-3=Low, 4-6=Medium, 7-8=High, 9-10=Very High
        if _sev_int <= 3 { .event.severity_class = "Low"
        } else if _sev_int <= 6 { .event.severity_class = "Medium"
        } else if _sev_int <= 8 { .event.severity_class = "High"
        } else { .event.severity_class = "Very High" }
        # Syslog RFC 5424: use syslog-specific lookup instead
        # CVSS: use CVSS-specific lookup instead
        del(.severity)
    } else {
        .event.severity_class = string(.severity) ?? ""  # text → event.severity_class (keyword)
        del(.severity)
    }
}

# --- 4b.1 NORMALIZE SEVERITY CLASS (known aliases only) ---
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

# --- 4c. POST-ECS CLEANUP (concern #68 + #89 + #90 + #112: MANDATORY) ---
# N/A unless known parser-owned temporary paths need explicit cleanup.
# Preserve vendor nulls, empty values, arrays and JSON types.

# --- 5. DEFAULTS ---
# Parser identity is required on success and failure; keep outside parse guards.
.observer.vendor = "{Vendor}"
.observer.product = "{Product}"
.ecs.version = "8.11.0"
if !exists(.source.ip) { .source.ip = "0.0.0.0" }
if !exists(.destination.ip) { .destination.ip = "0.0.0.0" }
if !exists(.source.port) { .source.port = 0 }
if !exists(.destination.port) { .destination.port = 0 }

# Sanitize IP fields (concern #110 + #129: cross-version compat)
_sip = string(.source.ip) ?? "0.0.0.0"
if contains(_sip, " ") { _sip = string(split(_sip, " ", limit: 2)[0]) ?? "0.0.0.0" }
if !(is_ipv4(_sip) || is_ipv6(_sip)) { _sip = "0.0.0.0" }
.source.ip = _sip
_dip = string(.destination.ip) ?? "0.0.0.0"
if contains(_dip, " ") { _dip = string(split(_dip, " ", limit: 2)[0]) ?? "0.0.0.0" }
if !(is_ipv4(_dip) || is_ipv6(_dip)) { _dip = "0.0.0.0" }
.destination.ip = _dip

# --- Optional GeoIP enrichment (disabled by default) ---
# Enable only when geoip_table is loaded and lookup cost is acceptable.
# Place AFTER IP sanitizer. Use sanitized .source.ip directly; do NOT recast/alias with `to_string(.source.ip) ?? ""`.
# Avoid high-volume traffic indices unless explicitly needed.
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

# --- 6. CONVERT BOOLEANS TO STRINGS (JSON parsers ONLY — concern #116) ---
# N/A by default: preserve native JSON booleans. An explicit helper conversion
# requires documented mapping compatibility; never rewrite raw vendor fields.
# --- 6-ALT. KV PHANTOM BOOLEAN PREVENTION (KV parsers ONLY — concern #142) ---
# ⚠️ Use this instead of Section 6 above for KV parsers (parse_key_value).
# Place BEFORE compact() in Section 4c/5.
# Non-recursive (KV output is flat). Nullifies phantom booleans from:
# (a) truncated logs (syslog MTU), (b) unquoted values with space, (c) empty values.
# . = map_values(.) -> |value| { if is_boolean(value) { null } else { value } }
# . = compact(., recursive: true, string: true)

# --- 7. CLEANUP ---
# Preserve .host (Vector syslog source) → observer.ip / observer.hostname
if exists(.host) && is_string(.host) {
    # concern #129: cross-version safe pattern (works on Vector 0.36.0 + 0.54.0)
    _vector_host = string(.host) ?? ""
    if _vector_host != "" {
        if is_ipv4(_vector_host) {
            .observer.ip = [_vector_host]
        } else if !exists(.observer.hostname) {
            .observer.hostname = _vector_host
        }
    }
}
del(.host)    # Vector adds .host as string, conflicts with ECS
del(.message) # Already saved in .event.original
# Vector file source adds .file as string (the source path) — conflicts with ECS file object.
# Preserve to log.file.path for traceability BEFORE delete (concern #170; auto-omits for
# non-file sources e.g. syslog/traffic). ⚠️ If THIS parser BUILDS a .file ECS object
# (.file.name/.file.hash from log content), capture the path at the TOP of the parser into a
# var instead (file-evidence overwrites .file before this line — concern #170).
if exists(.file) && is_string(.file) { .log.file.path = string!(.file) }
if exists(.file) && !is_object(.file) { del(.file) }

# --- 7z. NESTED RAW RETENTION (concern #171 revised — JSON parsers ONLY) ---
# Default: keep nested vendor objects/arrays as-is. Do NOT auto-flatten or snake_case vendor raw keys.
# Add explicit helper fields only when a nested value is mapping-unsafe or needed for queries.

# --- 8. TIMESTAMP (concern #108) ---
# @timestamp = ALWAYS now() (ingestion time)
."@timestamp" = now()
# ── Syslog/CEF parsers ONLY (concern #121): ──
# syslog_timestamp (NTP-synced relay) ALWAYS overrides device time for .timestamp
if exists(.syslog_timestamp) && is_timestamp(.syslog_timestamp) { .timestamp = .syslog_timestamp }
# ── Pure JSON parsers: OMIT the above line (concern #121) ──
# .timestamp stays as .event.created — no syslog relay involved
# ── JSON-over-syslog parsers: KEEP if parser extracts .syslog_timestamp from header ──
# ── EXCEPTION (concern #108): hsm-syslog.vrl-style parsers ──
# If .syslog_timestamp is NOT timezone-corrected (e.g. parse_syslog K8s hack returns server-local time),
# OMIT the override line above. Otherwise .timestamp will inherit incorrect TZ from header parse.

# --- 9. OFFICE HOURS DETECTION (concern #52: use .timestamp, NOT @timestamp) ---
# Office hours: Monday-Friday, 08:00 - 18:00 WIB (Asia/Jakarta)
# Type guard: post-compact (concern #38) bisa hapus .timestamp; JSON parser bisa biarkan
# .timestamp string mentah (event tanpa device event-time). is_timestamp() jaga DUA-DUANYA
# (null + tipe string), fallback ke @timestamp. JANGAN pakai `!= null` saja — string lolos & crash.
_ts_oh = ."@timestamp"
if exists(.timestamp) && is_timestamp(.timestamp) { _ts_oh = .timestamp }
_dow = to_int!(format_timestamp!(_ts_oh, format: "%u", timezone: "Asia/Jakarta"))
_hour = to_int!(format_timestamp!(_ts_oh, format: "%H", timezone: "Asia/Jakarta"))

if _dow >= 1 && _dow <= 5 && _hour >= 8 && _hour < 18 {
    .office_hours_status = "within"
} else {
    .office_hours_status = "outside"
}
```
