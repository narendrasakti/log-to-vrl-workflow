# ECS Quick Reference Card
*Fast lookup for VRL parser generation - prevents concern skipping*

---

## 🚫 DATA FIDELITY RULES (Concern #87) ⭐ FUNDAMENTAL

### ✅ ALLOWED Field Sources

| Source | Example | Rationale |
|--------|---------|-----------|
| **Raw vendor field** | `.action` kept as-is | Preserve vendor raw |
| **Direct ECS map** | `.source.ip = .src` | One-to-one copy (no interpretation), raw kept |
| **Operational derived** | `.timestamp = parse_timestamp(.t, ...)` | Infrastructure requirement |
| **Routing key** | `.index_name = "vendor-" + .type` | Pipeline routing (not analytical) |
| **Data hygiene** | snake_case keys, empty→null | Structural normalization |
| **Official spec lookup** | CEF/Syslog/CVSS severity mapping | Format spec defines it, NOT parser |

### ❌ FORBIDDEN Fields (DELETED FOREVER)

| Field | Why Forbidden | What to do instead |
|-------|---------------|--------------------|
| `event.outcome` | **BLACKLISTED** — ECS only allows `success`/`failure`/`unknown`, vendor values never match | Keep raw vendor status field |
| `event.severity_class` (manual) | Custom scale without official spec | Keep raw `.severity`. ✅ Exception: CEF/Syslog/CVSS spec lookup |
| `event.category` | Manual ECS array `["network"]` | Use root `.type` (raw vendor field) |
| `event.type` (ECS array) | Manual ECS taxonomy `["connection"]` | Use root `.type` (raw vendor field) |
| `event.kind` | Manual classification `alert`/`event` | Skip — analyst infers from context |
| Custom static tags | `tags = ["firewall"]` | Skip — analyst tags via Kibana |
| Hardcoded fallback | `.rule.name = "Unknown"` | Leave field absent if no raw source |
| Composite derived | `.event.action = .category + "_" + .verb` | Keep raw fields separate |

### 🎯 Core Principle
**Parser TIDAK BOLEH generate field yang valuenya kita decide manual / static / interpretation. Output WAJIB pure dari raw vendor log.**

---

## 🎯 IP/PORT FIELD ANALYSIS (Concern #88) ⭐ MANDATORY

### Pre-Generation Audit Checklist

**WAJIB scan sample log untuk SEMUA field names containing:**

```
src*       → source.ip / source.port / source.address
dst*       → destination.ip / destination.port / destination.address
source*    → source.*
dest*      → destination.*
client*    → biasanya source (server perspective)
server*    → biasanya destination (client perspective)
local*     → biasanya source (device perspective)
remote*    → biasanya destination (device perspective)
addr*, ip*, host*, port* → context-dependent
```

### Audit Command
```bash
# JSON logs
grep -oE '"\w*(?:src|dst|source|dest|client|server|local|remote|addr|ip|port|host)\w*"\s*:\s*"[^"]+"' sample.json

# CEF/KV logs
grep -oE '\b\w*(?:src|dst|source|dest|client|server|local|remote|addr|ip|port|host)\w*=[^ ]+' sample.log
```

### Decision Process
1. **Identify**: List all candidate fields
2. **Context**: Check vendor docs for perspective (source vs destination)
3. **Validate**: Ensure proper IP/port format
4. **Document**: Record mapping in FIELD-MAPPING.md
5. **Implement**: Use `is_ipv4()` validation
6. **Default**: Only if no raw field exists

---

## 📌 RULE.NAME PURITY (Concern #105)

### ❌ FORBIDDEN Anti-Patterns

| Pattern | Example | Why Wrong |
|---------|---------|-----------|
| **Synthetic prefix** | `"Forcepoint: " + _act` | Parser invention ≠ vendor data |
| **Static branding** | `"SOCRadar Alert"` | Differentiator exists in `observer.vendor` |
| **Title-case labels** | `"ICID Close"` (from `"ICID 123 close"`) | Interpretation ≠ raw log content |

### ✅ ALLOWED Sources for rule.name

| Source | Example | Notes |
|--------|---------|-------|
| **Vendor structured field** | `.rule.name = string!(.Rule)` | Direct from log |
| **CEF name header** | `.rule.name = string!(parsed.name)` | Standard CEF |
| **Pattern-matched verb** | `.rule.name = "close"` (from regex) | Tier 2 syslog, raw verb only |
| **Audit event activity** | `.rule.name = _eventName` | When no enforcement context |
| **Vendor signature** | `.rule.name = string!(.attack)` | IPS/threat signatures |

### Differentiator Strategy (no synthetic prefix needed)
```
event.dataset = "vendor.subtype"  ← grouping by source
.type         = "category"        ← high-level type
.subtype      = "raw_field_only"  ← ONLY if raw log has it
event.action  = "operation"       ← what happened
rule.name     = vendor_data_only  ← pure rule/activity name
```

---

## ⚖️ RULE.NAME vs EVENT.ACTION (Concern #128)

### Field Separation Rules

| Field | Purpose | When to Use |
|-------|---------|-------------|
| **`rule.name`** | Event identifier (APA yang terjadi) | **Primary field** — set **only if** vendor data exists. Absent rule/signature field → leave unset, jangan fabricate (concern #105) |
| **`event.action`** | Action verb from SEPARATE field | **ONLY** if vendor has distinct action field |

### Decision Matrix

| Vendor Data | Mapping | Example |
|-------------|---------|---------|
| **Single field** | → `rule.name` ONLY | `action_name: "GET_KYC"` → `.rule.name = "GET_KYC"` |
| **Two fields** | → Both fields | `act: "Accept"` + `rule_name: "Allow_Internal"` → `.event.action = "Accept"`, `.rule.name = "Allow_Internal"` |

### 🚫 FORBIDDEN: Duplication
```vrl
❌ .event.action = "login"
❌ .rule.name = "login"      # Same value = concern #104 violation
```

---

## 🔍 POST-PARSE VERIFICATION (Concern #126)

### Layer 1: Structural Check (MANDATORY)

| Field | Check | Required For |
|-------|-------|--------------|
| `.type` | exists, string, non-empty | All parsers |
| `.rule.name` | exists in SUCCESS path **only if extractable from vendor data** (concern #105) | All parsers |
| `.event.dataset` | format `{vendor}.{type}` | All parsers |
| `.timestamp` / `.event.created` | exists, type date | All parsers |
| `.event.original` | exists (raw preserved) | All parsers |
| `source.ip` / `destination.ip` | valid IP format if present | If log has IP data |
| `observer.ip` / `observer.hostname` | exists | Syslog WAJIB, JSON optional |
| `.index_name` | exists, non-empty | All parsers |

### Layer 2: Semantic Check

| Issue | Bad Example | Fix |
|-------|-------------|-----|
| **Improper type** | Numeric ID "12345" | Hardcode semantic category |
| **Forced subtype** | Signature ID → subtype | **Remove** — no natural data |
| **Synthetic rule.name** | "Unknown Event" | Remove or use `parse_error` |
| **Duplicate values** | `rule.name == subtype` | Split per concern #104 |
| **Static fallback** | Static text in fallback | Use `parsed_status = "failure"` |
| **Wrong IP semantics** | Client IP in destination | Swap to correct position |

---

## 📋 QUICK DECISION TREES

### Type/Subtype Strategy
```
IF vendor has module/facility field:
  → .type = semantic category (vpn, traffic, auth)
  → .subtype = raw module (preserves vendor fidelity)

IF vendor "topics" are severity tags:
  → DON'T use as type (derive from body pattern)

IF single-purpose parser:
  → .type = functional category, NOT vendor name
  → .subtype = DON'T SET
```

### Fallback Handling
```
IF body parse fails, header OK:
  → .parsed_status = "failure"
  → .parse_error = "reason"
  → DON'T set static rule.name
  → index_name = vendor (soft fail)

IF header fails completely:
  → index_name = "failed-parse" (hard fail)
```

---

## 🔗 Cross-References

- **Full guidelines**: [`.ai/reference/vrl-syntax-rules.md`](vrl-syntax-rules.md)
- **ECS standards**: [`.ai/reference/ECS-STANDARD.md`](ECS-STANDARD.md)
- **Workflow process**: [`.ai/workflows/log-to-vrl.md`](../workflows/log-to-vrl.md)
- **Mapping philosophy**: [`.ai/reference/ecs-mapping-philosophy.md`](ecs-mapping-philosophy.md)

**Key Concerns**: #87 (data fidelity), #88 (IP analysis), #105 (rule.name purity), #128 (field separation), #126 (verification)