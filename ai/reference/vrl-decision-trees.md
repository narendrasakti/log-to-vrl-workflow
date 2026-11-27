---
description: Quick decision trees — answer common parser-design questions in seconds
---

# VRL Decision Trees

> 📋 Quick reference for common decisions during parser development. Each tree has a one-page answer + concern references for full detail.

## 📑 Section Index

> Navigasi hemat token (detail: `.ai/token-optimization.md` Part B). Tiap tree self-contained — grep `Tree N` lalu baca satu tree saja, jangan full-read.

- Tree 1 — Format Selection (template mana?)
- Tree 2 — Set `.subtype`? (gold pattern, direct copy)
- Tree 3 — Vendor field → ECS atau root?
- Tree 4 — Timestamp handling
- Tree 5 — Severity routing
- Tree 6 — Index name routing
- Tree 7 — When to use `!` (abort)
- Tree 8 — Body parsing tier (syslog)
- Tree 9 — Delete vs preserve raw vendor field
- Tree 10 — New parser file atau update existing
- Tree 11 — HTTP / network protocol & version mapping
- Cross-Reference Index

---

## Tree 1: Format Selection (which template?)

```
Raw log sample 5-10 lines → cek struktur:
│
├─ Starts with "CEF:0|" or "CEF:1|" + 7-8 pipe-separated fields?
│   → 📋 CEF Template (vrl-templates.md)
│   → parse_cef(translate_custom_fields: true)
│   → Concerns: #21, #25, #26, #42, #51, #131
│
├─ Starts with "{" + valid JSON object?
│   → 📋 JSON Template (vrl-templates.md)
│   → parse_json() + merge with object()
│   → Concerns: #119, #120, #124, #145
│
├─ Multiple "key=value" pairs separated by spaces?
│   → 📋 KV Template (vrl-templates.md)
│   → parse_key_value()
│   → Concerns: #1, #117, #142, #143
│
├─ Comma-separated positional fields (no key=)?
│   → 📋 CSV Template (vrl-templates.md)
│   → parse_csv() + positional access
│   → Concerns: #132, #136
│
├─ Has "<PRI>" prefix or "TS HOST TAG: BODY" envelope?
│   → 📋 Syslog 3-Tier Template (vrl-templates.md)
│   → Tier 1: structured KV body → split-by-pattern
│   → Tier 2: free-form known patterns → regex chain
│   → Tier 3: completely unknown → header only + best-effort
│   → Concerns: #102, #107, #125, #127, #146
│
└─ Multiple formats from same source (e.g. CEF + KV)?
    → 📋 Multi-format dispatcher: {vendor}-cef+kv.vrl
    → Reference: f5-asm-cef+kv.vrl, fortigate-cef+kv.vrl
    → Concerns: #5, #71, #72
```

---

## Tree 2: Should I set `.subtype`? (GOLD PATTERN — direct copy, zero interpretation)

```
Raw log has a vendor-native CLASSIFICATION field?
│
├─ YES — vendor explicitly classifies the event/security-layer/module
│   │
│   │  Examples of qualifying vendor fields:
│   │  • FortiGate           subtype=app-ctrl|webfilter|ips|...
│   │  • Check Point         product_family=Threat|Endpoint|...
│   │  • Cloudflare          FirewallMatchesSources=[firewallManaged|firewallCustom|...]
│   │  • Microsoft 365       Workload=Exchange|SharePoint|...
│   │  • Trend Vision One    eventType=workbench|oat|inventory|...
│   │
│   ├─ GOLD PATH (concern #87 — zero interpretation):
│   │   → ✅ .subtype = <vendor_field_value>            (direct copy, preserve case)
│   │   → ✅ .event.dataset = "{vendor}." + downcase(.subtype)   (Fortigate convention, concern #77)
│   │   → ✅ .index_name = "{vendor}"                   (flat — type/subtype handle filtering)
│   │
│   ├─ FALLBACK (vendor field is array with multiple values)?
│   │   → Take FIRST element: .subtype = to_string(_arr[0]) ?? ""
│   │   → Or pick most-specific by priority (custom > managed) — document choice
│   │
│   └─ ANTI-PATTERN (DON'T do this — concern #87 violation):
│       ❌ Lookup table firewallManaged → "waf" (semantic interpretation)
│       ❌ Inferring subtype from combination of fields ("if X and Y, then Z")
│       ❌ Coining new short labels not present in vendor's own docs/data
│
└─ NO classification field exists
    │
    ├─ Severity field looks "categorical" (high/medium/low)?
    │   → ❌ DON'T use as subtype (concern #135)
    │   → Use event.severity_class instead
    │
    ├─ Action/verb field (allow/deny/blocked)?
    │   → ❌ DON'T use as subtype (concern #128)
    │   → Use event.action OR rule.name instead
    │
    ├─ Boolean flag (isInteractive, hasAttachment)?
    │   → ❌ DON'T fabricate subtype from boolean (concern #121)
    │   → Keep flat at root as snake_case field
    │
    ├─ Service/category that REPLICATES .type?
    │   → ❌ DON'T set duplicate (concern #104)
    │   → Skip subtype entirely
    │
    └─ Process/module name from syslog header (e.g. .process.name)?
        → ✅ OK: .subtype = downcase(.process.name) (Aruba pattern)
        → .event.dataset = "{vendor}." + .subtype
```

### Canonical examples (the triplet pattern)

| Vendor | `type` | Source field | `subtype` value | `event.dataset` |
|--------|--------|--------------|-----------------|-----------------|
| Cloudflare | `http` | `FirewallMatchesSources[0]` | `firewallManaged` | `cloudflare.firewallmanaged` |
| Cloudflare | `http` | `FirewallMatchesSources[0]` | `firewallCustom` | `cloudflare.firewallcustom` |
| Fortigate | `utm` | `subtype` field | `app-ctrl` | `fortigate.app-ctrl` |
| Fortigate | `traffic` | `subtype` field | `forward` | `fortigate.forward` |
| Trend V1 | `endpoint` | `eventType` | `workbench` | `trendmicro.workbench` |
| Microsoft 365 | varies | `Workload` | `Exchange` | `microsoft-365.exchange` |

> 🎯 **Default**: omit `.subtype` if uncertain. Better empty than fabricated.
> 🏆 **Gold pattern**: ketika `index_name` flat (single index per vendor), `type/subtype/event.dataset` jadi primary filtering dimension di Kibana. Direct copy = filter values authentic ke vendor terminology, raw vendor fields still preserved.

---

## Tree 3: Where to put a vendor field — ECS or root?

```
Vendor field with clear semantic meaning?
│
├─ Maps DIRECTLY to ECS field with same data type?
│   │
│   ├─ src/dst/source/destination IP, port, hostname → source.*/destination.*
│   ├─ user/username/account_id → user.*
│   ├─ rule/policy/signature/event_name → rule.name (concern #4)
│   ├─ severity (numeric) → event.severity (concern #54)
│   ├─ severity (text class) → event.severity_class (concern #91)
│   ├─ action/operation (verb) → event.action (concern #128)
│   ├─ device serial/MAC (observer) → host.id / observer.serial_number (concern #79)
│   ├─ src_zone/dst_zone (firewall) → observer.ingress.zone / observer.egress.zone (concern #41)
│   ├─ session duration → event.duration (NANOSECONDS!)
│   └─ bytes_sent/received → source.bytes / destination.bytes (concern #41)
│   → ✅ MAP TO ECS + del() raw field (concern #40)
│
├─ Vendor-specific concept (no ECS equivalent)?
│   → Keep flat at root as snake_case (concern #43)
│   → Tiap vendor index sendiri, no collision (ecs-mapping-philosophy.md)
│
├─ Ambiguous semantic (e.g. "Total Bytes64" ≠ source.bytes)?
│   → ❌ DON'T force ECS — keep flat at root
│   → Apply concern #103 (research-first, ask-last) jika unsure
│
└─ Field looks like ECS path (e.g. "user.name" string in vendor data)?
    → ⚠️ Watch for post-merge pollution (concern #24)
    → Convert to .user.name = string(.user) ?? ""; del(.user)
```

---

## Tree 4: How to handle a timestamp?

```
Timestamp format in log:
│
├─ RFC 3164 (`May 26 15:55:01`, no TZ)
│   → ⚠️ AMBIGUOUS — ask user device TZ (WIB? UTC?)
│   │
│   ├─ Device sends TZ field separately (`tz=+0700`)?
│   │   → ✅ PREFERRED: append + %z format
│   │   → `_tz_for_parse = string(.tz) ?? "+0000"`  ⚠️ baris terpisah (`+` > `??` → E651)
│   │   → `_ts_with_tz = _ts_str + " " + _year + " " + _tz_for_parse`
│   │   → `parse_timestamp(_ts_with_tz, "%b %d %H:%M:%S %Y %z")`
│   │
│   ├─ Device WIB, no TZ field?
│   │   → Append assessed offset explicitly, then parse with `%z`
│   │   → `_ts_with_tz = _ts_str + " " + _year + " +0700"`
│   │   → `.syslog_timestamp = parse_timestamp!(_ts_with_tz, "%b %d %H:%M:%S %Y %z")`
│   │   → Never subtract epoch seconds from a timezone-less parse; result depends on server/container TZ
│   │
│   └─ Device UTC?
│       → Append `+0000`, then parse with `%z`; never rely on server-local interpretation
│
├─ RFC 5424 (`2026-05-26T15:55:01+07:00`)
│   → ✅ TZ explicit → parse_timestamp w/ %:z directly
│
├─ ISO 8601 + Z suffix (`2026-05-26T08:55:01Z`)
│   → ⚠️ Z is LITERAL CHARACTER, NOT TZ (concern #67)
│   → `_ts_str = replace(string!(.field), "Z", "+0000")`
│   → `parse_timestamp(_ts_str, "%Y-%m-%dT%H:%M:%S%.f%z")`
│
├─ Epoch (unix timestamp in `eventtime`/`rt`)
│   → ✅ Always UTC by definition
│   → Watch overflow: epoch ms ÷ 1000 = float → to_int!() (concern #53)
│
└─ Custom vendor format (e.g. "20260526155501")
    → Use parse_timestamp w/ exact format
    → Document in FIELD-MAPPING.md
```

> 🎯 **Always**: `@timestamp = now()` (ingest time). NEVER overwrite from event time.
> 📋 **Hierarchy** (concern #108): `.timestamp` priority = `syslog_timestamp` > `event.created`.

---

## Tree 5: Severity routing

```
Vendor severity field:
│
├─ Numeric integer (0-10, 1-5, 0-100)?
│   → ✅ event.severity = to_int!(.severity)  (raw direct copy)
│   │
│   └─ Need text class too?
│       │
│       ├─ Format = CEF (ArcSight 0-10)?
│       │   → ✅ Lookup: 0-3=Low, 4-6=Medium, 7-8=High, 9-10=Very High
│       │
│       ├─ Format = Syslog (RFC 5424 0-7)?
│       │   → ✅ Per-level: 0=Emergency, 1=Alert, 2=Critical, ..., 7=Debug
│       │   → ⚠️ DO NOT collapse to 4 ranges — preserve all 8 levels
│       │
│       ├─ Format = CVSS (0-10)?
│       │   → ✅ Lookup: 0=None, 0.1-3.9=Low, 4-6.9=Medium, 7-8.9=High, 9-10=Critical
│       │
│       └─ Format = vendor-specific custom scale?
│           → ❌ DON'T invent class mapping (concern #87/#91)
│           → Keep .event.severity (numeric) only
│
├─ Text label ("High"/"Medium"/"Low"/"Critical")?
│   → ✅ event.severity_class = string(.severity) ?? ""  (direct)
│   → SKIP event.severity (no numeric)
│
└─ "Warning"/"Error"/"Info" (non-standard scale)?
    → ✅ event.severity_class = string(.severity) ?? ""  (preserve raw)
    → ❌ DON'T translate to numeric (concern #87)
```

> 📋 **Index template**: `event.severity: integer`, `event.severity_class: keyword` (concern #54).

---

## Tree 6: Index name routing

```
Any parser format:
│
├─ Successful, no operational need for separate index?
│   → Default `.index_name = "{vendor}"`
│
├─ Native type/module requires separate route?
│   → Use an explicit finite allowlist or bounded group map
│   → `.index_name = "{vendor}-{bounded-type}"`
│   → Never concatenate an arbitrary raw value into an index name
│
├─ Unknown/unclassified value with valid format/header?
│   → `.index_name = "{vendor}-other"`
│   → Omit fabricated type/subtype; preserve native raw classification
│
├─ Syslog header success + body success?
│   → Default `parsed_status="success", index_name="{vendor}"`
│   → A finite native type/group route remains optional
│
├─ Syslog header success + body failure/unclassified?
│   → `parsed_status="failure", index_name="{vendor}-other"`
│   → Bare `event.dataset="{vendor}"`; no fallback `rule.name`
│
└─ Hard header/format parse failure?
    → `parsed_status="failure", index_name="failed-parse"`
    → Concerns: #3, #34, #44, #86, #125, #136, #155
```

---

## Tree 7: When to use `!` (abort) operator?

```
Calling string()/to_int()/to_string()/downcase()/object()/array():
│
├─ Field is RAW input (not from merge/parse)?
│   ├─ .message → string!(.message) ✅
│   ├─ .host → string!(.host) ✅
│   └─ Pre-parse vendor field → string!(.field) ✅
│
├─ Field is post-merge / post-parse_json / post-parse_cef?
│   → ❌ E620 in Vector 0.36.0 (strict)
│   → ✅ Use string(.field) ?? "" pattern (concern #129)
│
├─ Element from split() array?
│   → split() returns [string] → element type = string
│   → ❌ to_string!() = E620 (already string)
│   → ✅ to_string(_v) without ! (concern #132)
│
├─ Element from parse_csv() array?
│   → parse_csv() returns [any] → element type = any
│   → ✅ to_string!(_v) WITH ! (bounds check fallible)
│
├─ Element from keys() array?
│   → keys() returns [string]
│   → ✅ to_string(_k) without !
│
├─ Array index access (parts[0], _arr[N])?
│   → Bounds check is fallible → ALWAYS need !
│   → ✅ string!(parts[0])
│
└─ Inside is_string()/is_object()/is_array() type guard?
    → Guard does NOT reliably narrow local var on Vector 0.54.0 (empirically verified 2026-05-29)
    → On Vector 0.36.0 strict, narrowing may apply → string!() can hit E620
    → ✅ Cross-version safe: string(.field) ?? "" — works either way
    → For arrays: _arr = array!(.x) extraction inside is_array() guard (REQUIRED for length())
    → See concern #109 (REVISED) + #158
```

> 📋 **Universal safe pattern** (works on Vector 0.36.0 + 0.54.0): `string(.field) ?? ""` (concern #129).

---

## Tree 8: Body parsing — Tier selection (syslog only)

```
Pre-Generation Assessment (concern #102) — sample 5-10 body lines:
│
├─ Body is structured KV/JSON/CEF inline (`[k:v]`, `k=v`, JSON, `CEF:0|...`)?
│   → 📋 Tier 1 — split-by-pattern OR parse_key_value() OR parse_json()/parse_cef()
│   → Reference: vrl-parsers/{aruba|sequis|postfix-structured}/...
│
├─ Body is free-form with KNOWN patterns per event type (sshd, named, ironport)?
│   → 📋 Tier 2 — regex chain with !exists(.rule.name) guards
│   → First match wins
│   → rule.name = raw verb from log content (per concern #105 — NOT title-case interpretation)
│   → Reference: vrl-parsers/{ironport|aruba}/...
│
└─ Body is completely random / vendor docs unavailable?
    → 📋 Tier 3 — header only + best-effort IP/keyword extraction
    → .parse_partial = "true"
    → .type = "syslog" (generic, intentional)
    → Reference: vrl-parsers/proxmox/...
```

---

## Tree 9: When to delete vs preserve raw vendor field?

```
Raw vendor field after ECS mapping:
│
├─ Already mapped to ECS path (e.g. .src → .source.ip)?
│   → ✅ del(.src) — concern #40 (no duplicate)
│   │
│   └─ Special case: CEF translate_custom_fields makes label = field name
│       → ❌ DON'T del() translated names (concern #131)
│       → e.g. cs1Label=policy_name → .policy_name (KEEP, this is data)
│
├─ Field is OVERWRITTEN for routing (.type = derived)?
│   → ❌ Save raw FIRST: .event_type = _raw_type; .type = derived
│   → del() = move (OK), overwrite = replace (NOT OK without preserve)
│   → Concern #144
│
├─ Field is non-ECS but useful?
│   → ✅ Keep flat at root, normalize to snake_case
│   → Concerns #43 (snake_case), #94 (acronyms)
│
├─ Field conflicts with ECS object path (e.g. .user as string vs object)?
│   → ⚠️ Convert to ECS path THEN del()
│   → e.g. .user (string) → .user.name = string(.user) ?? ""; del(.user)
│   → Concern #24 (post-merge field pollution)
│
└─ Field is Vector envelope (.host, .file, .message)?
    → .host → extract to observer.ip/observer.hostname FIRST, then del()
    → .message → del() (already saved to event.original Section 1)
    → .file (if string) → del() (conflicts with ECS file object)
    → Concerns #2, #16, #17, #35
```

---

## Tree 10: New parser file or update existing?

```
Vendor folder exists at vrl-parsers/{vendor}/?
│
├─ NO → CREATE: vrl-parsers/{vendor}/ + {vendor}-{format}.vrl
│
└─ YES → Check existing files:
    │
    ├─ Same FORMAT exists ({vendor}-cef.vrl while building CEF parser)?
    │   → UPDATE existing file
    │   → Bump version (concern #46) + changelog (concern #47)
    │
    ├─ Different FORMAT (existing CEF, new JSON)?
    │   → CREATE new file: {vendor}-{newformat}.vrl
    │   → Add INDEX.md entry (concern #99)
    │
    └─ Multi-format from same vendor source (e.g. F5 ASM CEF + KV)?
        → Choose ONE:
        │   ├─ Separate files: {vendor}-cef.vrl + {vendor}-kv.vrl (clearer ownership)
        │   └─ Dispatcher: {vendor}-cef+kv.vrl (single file, format detection)
        → Reference: f5-asm-cef+kv.vrl, fortigate-cef+kv.vrl
        → Concerns: #5, #71, #72
```

### Sub-decision: Same format, SAME vendor — single file vs split?

When existing parser already handles your log format AND vendor, but log feels operationally distinct:

```
Same format ({format}) same vendor ({vendor}) — both already in {vendor}-{format}.vrl?
│
├─ Same product, same module, same data source?
│   → SAME file. Just route by `_event_type` dispatcher in Section 2.
│   → e.g. trendmicro-vision-one-json.vrl handles workbench + OAT + inventory + activity
│       all in one file via `_event_type` detection.
│
├─ Different SUB-PRODUCT/MODULE within same vendor platform?
│   ├─ Significantly different volume profile (e.g. 1k EPS alerts vs 100k EPS telemetry)?
│   │   → Consider SEPARATE folder + file (better ILM/retention isolation)
│   │
│   ├─ Different lifecycle (real-time alerts vs batch inventory)?
│   │   → Consider SEPARATE file (dedicated index template, separate routing)
│   │
│   └─ Same volume + same lifecycle, just different event taxonomy?
│       → SAME file with `_event_type` dispatcher
│
└─ Same product but vendor explicitly publishes as separate dataset/API?
    → Match vendor's organizational boundary (e.g. Trend Workbench API vs OAT API
      → still same parser since both flow through same Logpush/Vision One JSON schema,
        but if vendor publishes them as separate datasets in their docs → consider split)

KEY HEURISTIC:
  Will SOC analysts query these together (e.g. correlate alerts + telemetry)?
    → SAME file (preserves cross-event JOIN-friendly index pattern)
  Are these consumed by different teams/dashboards/retention rules?
    → SEPARATE file
```

> 📖 Real example: in 2026-05-27 session, Trend Vision One's "Endpoint Activity Data" was
> initially considered for separate folder (`trendmicro-activity-monitoring/`) but turned out
> to be the SAME data as `_event_type = "endpoint-activity"` already handled in unified parser.
> Decision: keep in unified file, fix the existing branch instead. Avoided logic duplication.

---

## Tree 11: HTTP / Network protocol & version mapping

**Common confusion**: vendor sends `"HTTP/1.1"`, `"TCP"`, `"TLSv1.2"`, etc. Where do they go in ECS?

```
Vendor field value                    →  ECS target
═════════════════════════════════════════════════════════════════════════
"HTTP/1.1" / "HTTP/2" / "HTTP/3"      →  http.version
                                          (strip "HTTP/" prefix → "1.1"/"2"/"3")

"TLSv1.2" / "TLSv1.3" / "SSLv3"       →  tls.version
                                          (preserve vendor case per #87)

"AEAD-AES128-GCM-SHA256" (cipher)     →  tls.cipher
                                          (preserve verbatim)

"http" / "https" / "tls" / "dns"      →  network.protocol
"smtp" / "ssh" / "ftp" (lowercase)        (ECS spec: lowercase application protocol)

"TCP" / "UDP" / "ICMP" (raw vendor)   →  network.transport
                                          (preserve vendor case per #87 — DO NOT downcase)

"ipv4" / "ipv6"                       →  network.type
                                          (lowercase per ECS spec)
```

### Decision flow

```
Got a "protocol-ish" string from vendor?
│
├─ Has version number? (e.g. HTTP/1.1, TLSv1.2)
│   ├─ Application layer (HTTP) → http.version (strip prefix, keep "1.1")
│   └─ Transport security (TLS/SSL) → tls.version (preserve full string)
│
├─ Application name only? (http, dns, smtp)
│   → network.protocol (lowercase per ECS)
│
├─ L4 transport? (tcp, udp, icmp)
│   → network.transport (preserve vendor case — concern #87)
│
└─ L3 IP family? (ipv4, ipv6)
    → network.type (lowercase per ECS)
```

### Common mistakes

| Anti-pattern | Why wrong | Fix |
|--------------|-----------|-----|
| `network.protocol = "HTTP/1.1"` | ECS `network.protocol` = lowercase app proto, not HTTP version string | Use `http.version` |
| `network.protocol = "TCP"` | TCP is L4 transport, not application protocol | Use `network.transport` |
| `tls.version = "1.2"` | Vendor sends "TLSv1.2", `tls.version` keeps full string | Preserve `"TLSv1.2"` |
| `network.transport = downcase("TCP")` | Concern #87: NEVER downcase values | Direct copy, preserve case |

### Reference

- ECS spec: https://www.elastic.co/guide/en/ecs/current/ecs-network.html
- ECS spec: https://www.elastic.co/guide/en/ecs/current/ecs-http.html
- ECS spec: https://www.elastic.co/guide/en/ecs/current/ecs-tls.html

---

## Cross-Reference Index

| Tree | Topic | Primary Concerns |
|------|-------|------------------|
| 1 | Format selection | #5, #21, #71, #72, #102, #124 |
| 2 | `.subtype` decision | #44, #87, #104, #121, #128, #135 |
| 3 | ECS vs flat field | #4, #24, #40, #41, #43, #79 |
| 4 | Timestamp handling | #49, #53, #58, #67, #107, #108 |
| 5 | Severity routing | #54, #87, #91, #135 |
| 6 | Index name routing | #3, #44, #125, #136 |
| 7 | `!` operator decision | #21, #48, #50, #109, #129, #132 |
| 8 | Syslog body tier | #102, #105, #125, #146 |
| 9 | Delete vs preserve | #2, #16, #17, #24, #40, #131, #144 |
| 10 | New file vs update | #5, #46, #47, #71, #72, #99 |
| 11 | HTTP/Network protocol mapping | #87 |

> 📖 Full concern definitions → `/.ai/workflows/log-to-vrl.md` (search by concern number).
