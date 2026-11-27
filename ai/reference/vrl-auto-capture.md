# Smart Auto-Capture Pattern (Deprecated)

> **Do not use Pattern 1 for new parsers or repairs.** Blanket key renaming violates vendor raw-key fidelity, hides collisions, and can create unbounded mappings. Preserve native scalar keys only under a bounded proven schema; otherwise explicitly map searchable helpers. Enforce completeness with `validate-vrl-output.py --check-field-coverage`. Pattern 2 remains optional for documented persisted dashboard fields.

## 🎯 Goals

1. **Eliminate redundant per-field mappings** like `if !is_nullish(.PanOSXxx) { .xxx = string!(.PanOSXxx) }`
2. **Eliminate redundant null-fill blocks** like `if !exists(.field) { .field = null }`
3. **Handle acronyms correctly** (IPv4, SSL, URL, etc.)
4. **Reusable across all parsers** (just swap vendor prefix list)

---

## 🤖 Pattern 1: Smart Auto Snake_case (Deprecated — historical only)

### When to Use

Apply **AFTER** Section 3 ECS Mappings (where you map raw vendor field → ECS path manually) and **BEFORE** Section 4c POST-ECS CLEANUP.

### Code Pattern

```vrl
# --- 4. INDEX NAME + smart key normalization ---

# ⚠️ Concern #94: Define acronym array OUTSIDE the key loop (avoid re-creation per key)
_acronyms = [
    ["IPv4", "Ipv4"], ["IPv6", "Ipv6"], ["HTTPS", "Https"], ["HTTP", "Http"],
    ["JSON", "Json"], ["XML", "Xml"], ["URL", "Url"], ["URI", "Uri"],
    ["API", "Api"], ["SSL", "Ssl"], ["TLS", "Tls"], ["TCP", "Tcp"],
    ["UDP", "Udp"], ["DNS", "Dns"], ["DHCP", "Dhcp"], ["SMTP", "Smtp"],
    ["FTP", "Ftp"], ["VPN", "Vpn"], ["MAC", "Mac"], ["ID", "Id"],
    ["OS", "Os"], ["GP", "Gp"], ["SN", "Sn"],
]

_all_keys = keys(.)
for_each(_all_keys) -> |_i, _k| {
    _ks = to_string(_k)

    # Skip ECS namespaces yang sudah clean (lowercase atau dotted)
    if !starts_with(_ks, "@") {
        _clean = _ks

        # Step 1: Acronym pre-process via array+loop (concern #94)
        # Converts ACRONYM → PascalCase so snake_case regex doesn't split them
        for_each(_acronyms) -> |_, a| {
            _aa = array(a)    # concern #109: already inferred as array → tanpa !
            _clean = replace(_clean, to_string(_aa[0]), to_string(_aa[1]))
        }

        # Step 2: Strip vendor prefix (CONFIGURE PER PARSER)
        if starts_with(_clean, "PanOs") { _clean = replace(_clean, "PanOs", "") }
        # Other vendors examples:
        # if starts_with(_clean, "Forti") { _clean = replace(_clean, "Forti", "") }
        # if starts_with(_clean, "F5") { _clean = replace(_clean, "F5", "") }
        # if starts_with(_clean, "Cs") { _clean = replace(_clean, "Cs", "") }  # CrowdStrike

        # Step 3: PascalCase → snake_case
        _snake = replace(_clean, r'([a-z\d])([A-Z])', "$1_$2")
        _snake = replace(_snake, r'([A-Z]+)([A-Z][a-z])', "$1_$2")
        _snake = downcase(_snake)
        _snake = replace(_snake, r'[^a-z0-9]+', "_")
        _snake = replace(_snake, r'^_|_$', "")

        # Step 4: Replace key in event
        if _snake != "" && _snake != _ks {
            _val = get!(., [_ks])
            . = set!(., [_snake], _val)
            . = remove!(., [_ks])
        }
    }
}
```

### Examples

| Vendor field | Auto result |
|--------------|-------------|
| `PanOSVirtualSystem` | `virtual_system` ✅ |
| `PanOSConnectionMethod` | `connection_method` ✅ |
| `PanOSEventStatus` | `event_status` ✅ |
| `PanOSPublicIPv4` | `public_ipv4` ✅ |
| `PanOSSSLResponseTime` | `ssl_response_time` ✅ |
| `PanOSGPGatewayLocation` | `gp_gateway_location` ✅ |
| `DeviceSN` | `device_sn` ✅ |
| `HTTPMethod` | `http_method` ✅ |
| `URLCategory` | `url_category` ✅ |

### When MANUAL Mapping Still Needed

Auto-capture handles snake_case rename. Manual still needed for:

| Case | Example | Why |
|------|---------|-----|
| **ECS path** | `PanOSPublicIPv4` → `source.ip` | Auto would put at root `public_ipv4` |
| **Custom rename** | `PanOSGlobalProtectClientVersion` → `client_version` | Auto would be too long |
| **Type coercion** | `PanOSBytes` → `network.bytes` (int) | Auto preserves string |
| **Multi-source** | `cs1Label=Rule cs1=value` → `rule.name` | Need label resolution |

**Order**:
1. Section 3 ECS mappings (manual ECS path) — DULU
2. Section 4 Smart auto-capture loop — KEMUDIAN (handle sisanya)

---

## 🛡️ Pattern 2: Auto Null-Fill (Persisted Schema Fields)

### When to Use

For dashboard query consistency — ensure certain fields ALWAYS appear in output, even if empty (per concern #59).

Apply **AFTER** Section 4c empty→null+compact cleanup.

### Code Pattern

```vrl
# --- 5b. PERSISTED NULL FIELDS (concern #59) ---
# Ensure schema-required fields always present (null if empty)
# Used for dashboard query consistency
_required_string_fields = [
    "connection_error", "connection_error_id", "connection_method",
    "gateway_location", "gateway_selection_type", "ssl_response_time",
    "gateway_priority", "attempted_gateways", "gateway",
    "action_flags", "sequence_number", "virtual_system",
    "auth_method", "tunnel_type", "client_version",
    "endpoint_os_type", "endpoint_os_version", "portal",
    "quarantine_reason", "description", "event_id"
]

for_each(_required_string_fields) -> |_, f| {
    _fs = to_string(f)
    _val, _ = get(., [_fs])
    if _val == null { . = set!(., [_fs], null) }
}
```

### Per Parser

Customize `_required_string_fields` based on dashboard needs:

```vrl
# Palo Alto GlobalProtect
_required_string_fields = ["portal", "auth_method", "tunnel_type", ...]

# FortiGate UTM
_required_string_fields = ["fortiwf_action", "antivirus_action", "ips_action", ...]
```

---

## 📐 Smart Auto-Capture Architecture (Historical)

```
┌──────────────────────────────────────────────────────────┐
│ Section 3: ECS MAPPINGS (manual)                         │
│   - Map specific vendor fields → ECS paths               │
│   - source.ip, observer.*, host.*, user.*                │
│   - Type coercion (to_int, to_float)                     │
│   - Custom renames                                       │
└──────────────────────────────────────────────────────────┘
                          ↓
┌──────────────────────────────────────────────────────────┐
│ Section 4: INDEX NAME + SMART AUTO-CAPTURE               │
│   - Deprecated snake_case loop (Pattern 1)               │
│   - Renames remaining root keys without safety proof     │
│   - Acronym-aware                                        │
│   - Strips vendor prefix                                 │
└──────────────────────────────────────────────────────────┘
                          ↓
┌──────────────────────────────────────────────────────────┐
│ Section 4c: POST-ECS CLEANUP (concern #68)               │
│   - Empty string → null → compact                        │
└──────────────────────────────────────────────────────────┘
                          ↓
┌──────────────────────────────────────────────────────────┐
│ Section 5b: PERSISTED NULL FIELDS (Pattern 2, optional)  │
│   - Re-add required schema fields as null                │
└──────────────────────────────────────────────────────────┘
```

---

## 🧪 Test Pattern (paloalto-cef proof)

### Before (manual, ~25 lines)

```vrl
if !is_nullish(.PanOSEventStatus) { .event_status = string!(.PanOSEventStatus) }
if !is_nullish(.PanOSDescription) { .description = string!(.PanOSDescription) }
if !is_nullish(.PanOSAuthMethod) { .auth_method = string!(.PanOSAuthMethod) }
if !is_nullish(.PanOSTunnelType) { .tunnel_type = string!(.PanOSTunnelType) }
if !is_nullish(.PanOSPortal) { .portal = string!(.PanOSPortal) }
if !is_nullish(.PanOSConnectionError) { .connection_error = string!(.PanOSConnectionError) }
if !is_nullish(.PanOSConnectionErrorID) { .connection_error_id = string!(.PanOSConnectionErrorID) }
if !is_nullish(.PanOSConnectionMethod) { .connection_method = string!(.PanOSConnectionMethod) }
if !is_nullish(.PanOSAttemptedGateways) { .attempted_gateways = string!(.PanOSAttemptedGateways) }
# ... 15+ more lines
```

### After (smart loop, 5 lines)

```vrl
# Smart auto-capture (concern #43 enhanced) — handles ALL above automatically
# (Acronym list + vendor prefix strip + snake_case = same output)
_all_keys = keys(.)
for_each(_all_keys) -> |_i, _k| {
    # ... smart pattern (see Pattern 1)
}
```

---

## ⚠️ Caveats

### 1. Order Matters
Manual ECS mapping MUST come before smart loop:
```vrl
# ✅ CORRECT
.source.ip = string!(.PanOSPublicIPv4)   # manual ECS path FIRST
del(.PanOSPublicIPv4)                    # delete after map
# THEN smart loop (won't see PanOSPublicIPv4 anymore)

# ❌ WRONG
# Smart loop runs first → PanOSPublicIPv4 → public_ipv4 (root)
# Then manual mapping fails (key already renamed)
```

### 2. Acronym Array Outside Loop (concern #94)
The `_acronyms` array MUST be defined **outside** the `for_each(_all_keys)` loop.
If inside, it gets re-created for every key iteration (unnecessary allocation).

New vendors might have new acronyms. Add to `_acronyms` as discovered:
- Microsoft: `["XAML", "Xaml"]`, `["WPF", "Wpf"]`, `["MSAL", "Msal"]`
- AWS: `["IAM", "Iam"]`, `["EC2", "Ec2"]`, `["S3", "S3"]` (single chars OK)
- Generic: `["UUID", "Uuid"]`, `["GUID", "Guid"]`

### 3. ID vs Id Conflict
`PanOSEventID` → with `ID → Id` pre-process → `PanOSEventId` → snake_case → `pan_os_event_id` → strip prefix → `event_id` ✅

But `IDS` (Intrusion Detection System) → with naive replace `ID → Id` → `Ids` → `ids` (correct) ✅

Edge case: `MID` (Message ID) → `MId` → `m_id` (slightly off). Rare enough to ignore.

---

## 🚀 Rollout Plan (Cancelled)

Do not roll Pattern 1 into additional parsers. Existing uses require case-by-case migration preserving native keys, mapping safety, dashboards, detections, and active-index compatibility. Pattern 2 remains opt-in.

---

## Cross-References

- Concern #14, #43: snake_case key normalization (basis pattern)
- Concern #59: persisted null for schema fields
- Concern #87: NO MANUAL DECIDE (smart auto helps avoid manual interpretation)
- Concern #89: trailing empty key= quote (preserves field for auto-capture)
- Concern #92: declarative array+loop for ECS mappings
- Concern #93: dynamic delete array
- Concern #94: acronym array outside loop (performance)
- Concern #95: `includes()` for long OR conditions
- Concern #96: timestamp fallback loop
- Concern #171: nested catch-all flatten (object + array support — Improvement B, 27 parsers, 2026-06-22)
- `vrl-templates.md`: Shared Sections (where pattern fits — section 7z for JSON catch-all)
- `vrl-syntax-rules.md`: detailed patterns for concerns #89-#96
