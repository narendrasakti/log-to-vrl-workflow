# Standardized ECS Field Mapping

> ⚠️ **WAJIB IKUTI** - Semua parser harus map ke ECS field yang sama!
>
> 🚫 **Concern #87**: Parser HARAM generate field via manual interpretation. FORBIDDEN: `event.outcome` (BLACKLISTED TOTAL), `event.category`, `event.type` (array), `event.kind`, custom static tags. Vendor status/result → flat vendor field (`alert_status`, `incident_status`), NEVER `event.outcome`. ALLOWED: direct copy raw vendor field → ECS while preserving vendor raw field, official spec lookup (#91).
>
> 📌 **Scope note**: This doc shows ECS conventions + sample mappings dari beberapa vendor representatif. **Vendor-specific complete mapping** ada di `vrl-parsers/{vendor}/FIELD-MAPPING.md` (concern #62). Kalau ada vendor baru, dokumentasi field mapping-nya di FIELD-MAPPING.md, **bukan di sini**.

---

## Tenable Security Center product boundary

`tenable-sc` handles NessusHealth system/scanner regular API snapshots; `tenable-nessus` remains the separate CLI syslog format. Header time is explicit Jakarta time; native payloads remain source-only, curated timezone/scanner helpers searchable. v1.3 explicitly requested bounded single-event aggregation: recoverable boundary cuts are partial successes, not complete payload claims; corrupt/unknown/overbound inputs fail. No fanout or cross-line joins. Existing long timezone helper unchanged; new double helper preserves fractional offsets. See [mapping and deployment gate](../../vrl-parsers/tenable-sc/FIELD-MAPPING.md). Active mapping/simulation/bulk gates remain blocked.

## Kaspersky product boundaries

Active product identifiers: `kaspersky-security-center` (JSON-wrapped/direct RFC5424 and CEF), `kaspersky-kata` (CEF). Success index_name and event.dataset equal the product identifier; validate vendor/product before enrichment. Wrong/unknown product: failed-parse with parsed_status + parse_error and exact original; never generic silent success. Legacy `kaspersky` remains deprecated compatibility only, not an alternate active parser. See [KSC mapping/migration](../../vrl-parsers/kaspersky-security-center/FIELD-MAPPING.md), [KATA mapping](../../vrl-parsers/kaspersky-kata/FIELD-MAPPING.md), [regression](../../vrl-parsers/kaspersky-security-center/test-product-split.py). New identifiers require reviewed templates and fresh indices/rollover; active mappings/dashboard/template simulation remain external gates. Existing native mappings/time semantics unchanged.

## Core Fields (REQUIRED)

| ECS Field | Description | Fortigate CEF | F5 CEF | F5 KV | Flowmon CEF | Sophos KV |
|-----------|-------------|---------------|--------|-------|-------------|-----------|
| `source.ip` | Client/attacker IP | `src` | `src` | `client_ip` | `src` | `src_ip` |
| `source.port` | Client port | `spt` | `spt` | `client_port` | - | `src_port` |
| `destination.ip` | Target/server IP | `dst` | `dst` | `dest_ip` | `dst` | `dst_ip` |
| `destination.port` | Target port | `dpt` | `dpt` | `dest_port` | - | `dst_port` |
| `event.original` | Raw log | `.message` | `.message` | `.message` | `.message` | `.message` |
| `event.action` | Action taken | `act` | `act` | `action` | - | `log_subtype` |
| `.timestamp` | Event time. Syslog/CEF: syslog header time wins (KANONIK, relay NTP-synced — rule `vrl-parser.md` Timestamp precedence). JSON: device event time (`.event.created`, #121) | `parse_syslog()` | `parse_syslog()` | - | `parse_syslog()` | `timestamp` |
| `@timestamp` | Ingestion time | `now()` | `now()` | `now()` | `now()` | `now()` |
| `.ecs.version` | ECS version | `"8.11.0"` | `"8.11.0"` | `"8.11.0"` | `"8.11.0"` | `"8.11.0"` |
| `.index_name` | Index name | `fortigate-{type}` | `f5-asm` | `f5-asm` | `flowmon-ads` | `sophos-{type}` |
| `.type` | Log type (standardized) | `traffic`/`utm`/`event` | `asm` | `asm` | `ads` | `firewall`/`ips` |
| `.subtype` | Log subtype | `forward`/`local` | - | - | - | - |

---

## Observer (Device Info)

| ECS Field | Description | Fortigate CEF | F5 CEF | F5 KV | Flowmon CEF |
|-----------|-------------|---------------|--------|-------|-------------|
| `observer.vendor` | Vendor name | `deviceVendor` | `deviceVendor` | `device_vendor` | `deviceVendor` |
| `observer.product` | Product name | `deviceProduct` | `deviceProduct` | `device_product` | `deviceProduct` |
| `observer.version` | Version | - | `deviceVersion` | `device_version` | `deviceVersion` |
| `observer.hostname` | Device hostname | - | `dvchost` | `hostname` | - |
| `observer.ip[]` | Device IP | - | `dvc` | `bigip_mgmt_ip` | - |
| `observer.serial_number` | Serial | `deviceExternalId` | - | - | - |
| `observer.ingress.zone` | Source zone | `FTNTFGTsrcintf` | - | - | - |
| `observer.egress.zone` | Destination zone | `FTNTFGTdstintf` | - | - | - |
| `observer.ingress.interface.name` | Inbound interface | - | - | - | - |
| `observer.egress.interface.name` | Outbound interface | - | - | - | - |

---

## Event Fields

| ECS Field | Description | Fortigate CEF | F5 CEF | F5 KV |
|-----------|-------------|---------------|--------|-------|
| `event.action` | Action taken | `act` | `act` | `action` |
| `event.severity` | Severity level (numeric) | `severity` | `severity` | - |
| `event.severity_class` | Severity text class — official spec lookup ONLY (#91) | CEF spec | CEF spec | direct text |
| `event.code` | Log ID/code | `FTNTFGTlogid` | - | - |
| `event.id` | Unique event ID | - | `externalId` | `support_id` |
| `event.dataset` | Dataset name | `fortigate.{subtype}` | - | - |
| `event.reason` | Reason/description | - | - | `reason` |
| `event.risk_score` | Risk score | - | `violation_rating` | - |
| `event.created` | Event timestamp | - | `rt` (epoch ms) | - |
| `event.duration` | Duration (nanoseconds!) | - | - | - |
| `event.start` | Session start time | - | - | - |
| `log.level` | Log level | `FTNTFGTlevel` | - | - |

### event.severity_class — Official Spec Lookup + Canonical Labels (#54/#91)

Numeric severity selalu direct-copy ke `event.severity` dengan coercion integer bila perlu; raw vendor severity tetap dipertahankan. Numeric → text class HANYA via official format spec yang terverifikasi, BUKAN manual interpretation. Jika skala vendor belum terbukti, hasil yang benar adalah `event.severity` saja tanpa `event.severity_class`. Jika event sumber memiliki text severity, parser WAJIB direct-copy ke `event.severity_class`, lalu normalize casing/known aliases ke canonical labels. Event tanpa severity tidak membuat field ini.

| Spec | Range | Class |
|------|-------|-------|
| **CEF (ArcSight)** | 0-3 | Low |
| **CEF** | 4-6 | Medium |
| **CEF** | 7-8 | High |
| **CEF** | 9-10 | Very High |
| **Syslog (RFC 5424)** | 0 | Emergency |
| **Syslog** | 1 | Alert |
| **Syslog** | 2 | Critical |
| **Syslog** | 3 | Error |
| **Syslog** | 4 | Warning |
| **Syslog** | 5 | Notice |
| **Syslog** | 6 | Informational |
| **Syslog** | 7 | Debug |
| **CVSS** | 0 | None |
| **CVSS** | 0.1-3.9 | Low |
| **CVSS** | 4-6.9 | Medium |
| **CVSS** | 7-8.9 | High |
| **CVSS** | 9-10 | Critical |

Custom/vendor-specific scale tanpa official reference = **FORBIDDEN** (concern #87). URL placeholder, mapping tidak lengkap/konfliktif, atau hasil pencarian tanpa dokumentasi vendor eksplisit bukan bukti skala.

Canonical output labels:

- Syslog/RFC family: `Emergency`, `Alert`, `Critical`, `Error`, `Warning`, `Notice`, `Informational`, `Debug`
- Generic risk family: `Low`, `Medium`, `High`, `Very High`, `Verbose`
- CVSS-only zero score: `None`

Required parser hygiene: when a source text severity exists, assign `event.severity_class` and run the final normalizer from [`.ai/reference/vrl-syntax-rules.md`](vrl-syntax-rules.md:1633). It fixes aliases/casing only (`info`/`Information` → `Informational`, `Very-High`/`very high` → `Very High`); unknown labels stay unchanged. No source severity means no assignment.

---

## Network Fields

| ECS Field | Description | Fortigate CEF | F5 CEF | F5 KV | Palo Alto CEF |
|-----------|-------------|---------------|--------|-------|---------------|
| `network.protocol` | Protocol | - | `app` (lowercase) | `http_protocol_indication` | - |
| `network.transport` | Transport (tcp/udp) | `proto` | - | - | `proto` |
| `network.bytes` | Total bytes | - | - | - | `PanOSBytes` |
| `network.packets` | Total packets | - | - | - | `PacketsTotal` (cn2) |
| `source.bytes` | Bytes sent by source | - | - | - | `out` |
| `source.packets` | Packets sent by source | - | - | - | `PanOSPacketsSent` |
| `destination.bytes` | Bytes received | - | - | - | `in` |
| `destination.packets` | Packets received | - | - | - | `PanOSPacketsReceived` |

---

## HTTP Fields

| ECS Field | Description | Fortigate CEF | F5 CEF | F5 KV |
|-----------|-------------|---------------|--------|-------|
| `http.request.method` | HTTP method | - | `requestMethod` | `http_method` |
| `http.response.status_code` | Response code | - | `response_code` (cn1) | - |
| `http.version` | HTTP version | - | - | `http_protocol_info` |

---

## URL Fields

| ECS Field | Description | Fortigate CEF | F5 CEF | F5 KV |
|-----------|-------------|---------------|--------|-------|
| `url.path` | Request path | - | `request` | `client_request_uri` |
| `url.domain` | Domain/host | - | - | `host` |

---

## Geo Fields

| ECS Field | Description | Fortigate CEF | F5 CEF | F5 KV |
|-----------|-------------|---------------|--------|-------|
| `source.geo.country_name` | Country name | `FTNTFGTsrccountry` | - | - |
| `source.geo.country_iso_code` | Country code | - | `geo_location` (cs6) | `client_ip_geo_location` |
| `destination.geo.country_name` | Dest country | `FTNTFGTdstcountry` | - | - |

---

## User Fields

| ECS Field | Description | Fortigate CEF | F5 CEF | F5 KV |
|-----------|-------------|---------------|--------|-------|
| `source.user.name` | Username | - | `suser` | - |
| `source.user.id` | User ID | - | `suid` | - |

---

## Rule/Policy Fields

| ECS Field | Description | Fortigate CEF | F5 CEF | F5 KV |
|-----------|-------------|---------------|--------|-------|
| `rule.name` | Rule/signature name | (subtype-specific) | `name` | `bot_name` |
| `rule.id` | Rule/signature ID | - | `sig_ids` | - |
| `rule.ruleset` | Policy/profile | - | `policy_name` (cs1) | `class` |
| `rule.category` | Attack type/category | (subtype-specific) | `attack_type` (cs4) | `bot_signature` |
| `rule.description` | Description | - | - | `bot_signature_category` |
| `rule.uuid` | Rule UUID | - | - | - |

AWS WAF JSON: `terminatingRuleId` → `rule.name`; separate `action` → `event.action` (exact copies, no inferred severity/outcome). Full mapping: [AWS WAF](../../vrl-parsers/aws-waf/FIELD-MAPPING.md).

AWS VPC Flow Logs CSV (verified default 14-column contract only): single `action` → `rule.name` only under the local single-source convention; no duplicate `event.action`, inferred severity or outcome. `srcaddr`/`dstaddr` and `srcport`/`dstport` → endpoint quartet; unavailable uses sanitized sentinel defaults. Native `start`/`end` epoch seconds become timestamps in place; `start` → `event.created`/`timestamp`, `@timestamp` remains ingest time. Custom order cannot be inferred from version or same-type values. Full mapping and rollout restrictions: [AWS VPC Flow Logs](../../vrl-parsers/aws-vpc-flow-logs/FIELD-MAPPING.md).

### rule.name Subtype-Specific Mapping

> ⚠️ **PENTING!** `rule.name` beda source tergantung log subtype

#### Fortigate

| Subtype | `rule.name` dari | `rule.category` dari | Sample |
|---------|------------------|---------------------|--------|
| `app-ctrl` | `FTNTFGTapp` | `FTNTFGTappcat` | `Google.Search` |
| `ips` | `FTNTFGTattack` | - | `HTTP.URI.SQL.Injection` |
| `webfilter` | `FTNTFGTcategory` | - | `Malicious Websites` |
| `virus` | `FTNTFGTvirus` | - | `EICAR_TEST_FILE` |
| `emailfilter` | `"spam"` | - | - |
| `event:*` | `.name` (cleaned) | - | `tunnel-up` |

#### F5 ASM

| Format | `rule.name` dari | Sample |
|--------|------------------|--------|
| CEF | `name` | `Successful Request`, `SQL Injection` |
| KV (Bot) | `bot_name` | `Android-Mail`, `Googlebot` |

#### Palo Alto (PAN-OS CSV)

| Subtype | `rule.name` dari | Sample |
|---------|------------------|--------|
| `THREAT` | `Threat/Content Name` (field 33) | `SQL Injection` |
| `TRAFFIC` | `Rule` (field 12) | `Allow-Internet` |
| `CONFIG` | `Command` (field 14) | `set deviceconfig system` |
| `SYSTEM` | `Event ID` (field 14) | `general`, `auth-success` |
| `GLOBALPROTECT` | `Event ID` (field 14) | `gateway-auth`, `portal-auth` |

#### Palo Alto (CEF — Log Forwarder format)

> ⚠️ LF format swaps `deviceEventClassId` ↔ `name`: `deviceEventClassId` = log type (`THREAT`), `name` = subtype (`url`, `vulnerability`). Parser handles swap automatically.

| Type | Subtype | `rule.name` | `rule.id` | `rule.ruleset` | `rule.uuid` |
|------|---------|------------|-----------|----------------|-------------|
| `threat` | `vulnerability`, `spyware`, `virus`, `wildfire-virus` | `PanOSThreatID` name part (strip `(id)`) | `PanOSThreatID` ID part | `cs1` (`Rule` label) — only when `rule.id` exists | `PanOSRuleUUID` |
| `threat` | `url`, others without `PanOSThreatID` | `cs1` (`Rule` label) | — | — | `PanOSRuleUUID` |
| `traffic` | any | `cs1` (`Rule` label) | — | — | `PanOSRuleUUID` |

**PanOSThreatID format**: `"Microsoft Windows NTLMSSP Detection(92322)"` → `rule.name = "Microsoft Windows NTLMSSP Detection"`, `rule.id = "92322"`

**Deduplication rule**: `rule.ruleset` only set when `rule.id` exists — prevents `rule.name == rule.ruleset` duplication for subtypes without a threat signature.

---

## Service Fields

| ECS Field | Description | Fortigate CEF | F5 CEF | F5 KV |
|-----------|-------------|---------------|--------|-------|
| `service.name` | Service/VS name | - | - | `virtual_server_name` |
| `service.type` | Profile name | - | - | `profile_name` |

---

## User Agent Fields

| ECS Field | Description | Fortigate CEF | F5 CEF | F5 KV |
|-----------|-------------|---------------|--------|-------|
| `user_agent.os.name` | OS name | - | - | `os_name` |
| `user_agent.name` | App name | - | - | `application_display_name` |
| `user_agent.version` | App version | - | - | `application_version` |

---

## Device Fields

| ECS Field | Description | Fortigate CEF | F5 CEF | F5 KV |
|-----------|-------------|---------------|--------|-------|
| `device.id` | Device ID | - | - | `device_id` |

---

## Mandatory Output Fields (REQUIRED — all parsers)

Di luar field ECS umum, setiap parser WAJIB output:

| Field | Source | Concern |
|-------|--------|---------|
| `.parser_version` | Header version (Section 1) | #150 |
| `.event.created` | Device event time | #108 |
| `.timestamp` | Queryable time (device or syslog) | #108 |
| `@timestamp` | `now()` ALWAYS | — |
| `.office_hours_status` | `"within"`/`"outside"` | #11, #149 |
| `.parsed_status` (syslog only) | `"success"`/`"failure"` | #125 |
| `.parse_error` (syslog only) | Error reason on failure | #125 |
| `.syslog_timestamp` (syslog only) | Header time (NTP-synced) | #107 |
| `.syslog_ip` / `.syslog_hostname` (syslog only) | Header relay identity | #107 |

## Defaults (REQUIRED for every primary parser)

Apply this to every parser that establishes an event output contract. Do not add it to downstream `60_custom-usecase` / detection-only enrichment transforms: they consume an already-parsed event and must not mutate endpoint identity.

Map and sanitize vendor endpoint fields first. Then apply the fallback tuple as the final endpoint operation, before cleanup:

```vrl
.ecs.version = "8.11.0"
# Map and sanitize supplied source/destination fields above this block.
if !exists(.source.ip) { .source.ip = "0.0.0.0" }
if !exists(.destination.ip) { .destination.ip = "0.0.0.0" }
if !exists(.source.port) { .source.port = 0 }
if !exists(.destination.port) { .destination.port = 0 }
."@timestamp" = now()
```

Equivalent stronger logic is valid: a sanitizer may replace missing, null, malformed, or out-of-range endpoint values with the same defaults. The output requirement is unconditional presence of the complete four-field tuple, retaining valid vendor values unchanged.

---

## Cleanup (REQUIRED)

```vrl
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
del(.host)      # Conflicts with ECS host object
del(.message)   # Duplicate with .event.original
# Vector file source adds .file as string — conflicts with ECS file object
if exists(.file) && !is_object(.file) { del(.file) }
```
