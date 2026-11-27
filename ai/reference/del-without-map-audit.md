# Audit: `del()` Without Mapping → Silent Data Loss (concern #176)

> **One-liner**: a raw vendor field gets `del()`'d in a parser but was **never copied
> to an ECS field first** → its value disappears (survives only inside `event.original`,
> not queryable in Kibana). This is the **non-JSON sibling of concern #171** (which covers
> nested objects in JSON parsers).

## Why this happens

CEF/KV parsers keep hand-maintained cleanup blocks for runtime/helper/conflict fields.
Those blocks are **denylists** and they **drift**:

- A new vendor field that is **not** in the list → stays as vendor-original raw output
  (expected enriched-raw behavior).
- A field that **is** `del()`'d but was **never mapped/copied** → lost permanently.

The bug is the second case. It's invisible: the event still parses "successfully", the index
still routes, tests still pass — the field is just silently gone.

## The rule

> Every `del(.x)` of a **raw vendor key** MUST be preceded by a mapping/copy that **reads** `.x`:
> `.ecs.field = .x`, an `exists(.x)` coercion block, or value-capture `.y = del(.x)`.
> If a field has no ECS home, **leave it with vendor-original naming/casing** — do **not**
> `del()` it into oblivion and do **not** rename it to snake_case.

⚠️ Caveats when fixing:
- **Concern #87**: a vendor `outcome`/`status`/`result` field maps to a **flat vendor field**
  (`action_outcome`, `scan_status`, …), **never** `event.outcome`/`event.category`.
- **Concern #170 (`.file` clobber)**: if you map a field into `file.*`, the Vector source
  path in `.file` (string) gets overwritten — capture `log.file.path` **early**, before the
  `.file` object is built.
- **IP-typed fields (#173)**: validate `is_ipv4`/`is_ipv6` per value before mapping to `source.ip`/etc.

## How to check (any parser)

```bash
# scan every parser, non-JSON only (JSON → see the catch-all caveat below)
python3 scripts/audit-del-without-map.py --nonjson

# scan everything (includes JSON, low signal)
python3 scripts/audit-del-without-map.py

# one parser, show the noise group too
python3 scripts/audit-del-without-map.py vrl-parsers/paloalto/paloalto-cef.vrl -v
```

The script lists flat single-segment keys that are `del()`'d but have **zero** other
references. A hit is a **CANDIDATE, not a verdict** — classify it:

| Verdict | How to tell | Action |
|---|---|---|
| **Real loss** | Field appears **with a value in the parser's `SAMPLES.md`** | Map before delete |
| **Defensive** | Field **absent from samples** (CEF standard key the vendor never emits) | Leave the `del()` |
| **Intentional drop** | Low-value telemetry (ML internals, `date`/`time` split into a timestamp, syslog header `facility`/`severity`/`procid`) | Leave; note in changelog |
| **True duplicate** | A differently-named key carries the same value (verify it exists) | Leave; comment why |

Confirm with:
```bash
rg -o '\bFIELDNAME=\S+' vrl-parsers/<vendor>/SAMPLES.md   # present-with-value = real loss
```

### JSON caveat (why `--nonjson`)

JSON parsers using the **concern #171 hybrid catch-all** capture leftover keys generically via
`for_each(keys(.)) → flatten()`. The audit's literal-reference scan can't see that "read", so
it **over-reports** on JSON parsers. For JSON, governance is #171 (nested) — the script tags
those files `[JSON catch-all #171 — likely captured, low signal]` and `--nonjson` skips them.

## Triage snapshot — 2026-06-19

Run: `python3 scripts/audit-del-without-map.py --nonjson` → 88 candidates across 14 non-JSON
parsers. Most are **defensive / intentional / true-duplicate**. Spot-checked against `SAMPLES.md`:

### ✅ Fixed (2026-06-19)
- **paloalto-cef v3.19** — `request` → `url.original`+`dns.question.name`, `fileId` → `file.id`,
  `cnt` → `event.count`, IPv6 `c6a2`/`c6a3` → `source.ip`/`destination.ip`. (`dtz` left: device
  timezone, no ECS value.)
- **f5-asm v3.9** (`-kv`, `-cef+kv`) — `request_status` (WAF bot/anomaly verdict) → kept flat as
  `request_status` keyword (no ECS home; removed the `del()`). `-cef` already passed it through.
- **fortisandbox-cef v3.10** — `status` → flat `scan_status`; `pfendtm` (epoch) → `pf_end_time`
  (date, `from_unix_timestamp`, mirroring `scanend`→`scan_end`).
- **fortigate-cef v3.12 / cef+kv v3.9** — `outcome` (`negotiate_error`) → flat `action_outcome`
  (NOT `event.outcome`, #87). `-kv` has no `outcome`.
- **easynac-cef v3.9** — `cat` (`application`/`system`) → flat `easynac.category` (NOT `event.category`).
- **fortiweb-cef v3.11** — `outcome` (`success`, in samples) → flat `action_outcome` (same pattern as fortigate; NOT `event.outcome`).

> All fixes verified with `vector vrl` against each parser's `SAMPLES.md`; raw key `del()` retained
> (removed after promotion). Re-run audit: f5-asm / fortisandbox / easynac now clean; the `outcome`
> hit cleared from fortigate.

### ⚪ Defensive / intentional (no action)
- `trendmicro-tippingpoint-cef`: `request`/`suser`/`duser`/`dhost`/`sntdom`/`dntdom` — **absent from samples** (CEF standard keys TippingPoint doesn't emit).
- `fortigate-cef`/`cef+kv` (still flagged after the `outcome` fix): `fgtcat` (= `0`, low-value category id), `filename` (**absent from samples**), `externalID` (casing variant — real mapping uses `externalId`), `date`/`time` (header remnants folded into `@timestamp`), `observer_ip_or_host`/`observer_hostname` (**named regex capture groups** in the header pattern — temp, consumed to set `observer.*` then deleted).
- `fortigate`/`fortiweb`/`fortisandbox`: `date`/`time`/`timezone*`/`tz`/`logver` — header/time remnants folded into `@timestamp`/`event.created`.
- `fortiweb`: `ml_*` (17–22 fields) — ML engine internals, low SOC value; intentional drop.
- `mikrotik`/`hsm` syslog: `facility`/`severity`/`appname`/`procid`/`msgid`/`structured_data` — syslog header parts already consumed.
- `fortianalyzer-cef`: `outcome` — **absent from samples** (defensive; unlike fortigate/fortiweb where it IS present).
- `safeline-syslog`: `req_*` block — author-labeled "redundant copies"; **verify** the canonical key exists before trusting.

> Re-run after any parser change. A clean `--nonjson` run (0 real-loss after triage) is the goal;
> defensive/intentional hits are expected to remain and should be understood, not "fixed".
