---
description: Repair an existing VRL parser when sample output mapping is wrong
---

# Repair VRL Parser Workflow

Use this when a parser already exists and user sends real samples showing bad mapping. Do not create a new parser unless the format is different.

## Required context

Read these first, but only the relevant sections:

1. `log-to-vrl.md` — parent workflow; this repair flow is a fast path for Step 7.5 field review failures.
2. `../skills/log-to-vrl.md` — role, priorities, common pitfalls.
3. `../reference/read-map.md` — choose exact ECS/reference sections for detected format.
4. `../reference/ecs-mapping-philosophy.md` — ECS vs flat/vendor-field decision tree.
5. `../reference/vrl-syntax-rules.md` — VRL safe syntax and known parser errors.
6. `../reference/vrl-error-patterns.md` — compile/runtime error fixes.
7. `../reference/vrl-performance.md` — optimize only after correctness.

## Relation to `log-to-vrl.md`

- Use `log-to-vrl.md` for new parser creation or full onboarding.
- Use this file for existing parser repair when output mapping is wrong.
- If repair discovers new format, nested schema, index-template change, or uncertain semantics, jump back to `log-to-vrl.md` full workflow.

## Steps

1. **Scope**
   - Identify vendor folder and parser file.
   - Run `git status` in the relevant repo before edits.
   - Read existing parser plus vendor `FIELD-MAPPING.md` / `SAMPLES.md` if present.

2. **Sample audit**
   - Use real user samples only.
   - Detect format: JSON, CEF, KV, syslog, CSV.
   - List important raw fields: time, src/dst, action, rule, URL, HTTP, TLS, threat, status, bytes.

3. **Current output check**
   - Run parser against 3–10 representative samples.
   - Capture output.
   - Mark: parse failure, missing fields, wrong ECS namespace, duplicate values, wrong type.

4. **Mapping sanity checklist**
    - `source.*` / `destination.*`: direction correct, IP valid, port integer; no placeholder IP.
    - `event.created` / `timestamp`: valid timezone-resolved device time first; valid syslog time fallback; retain both source timestamps.
    - `@timestamp`: ingest time only.
    - `rule.name`: vendor rule/event name only; no static fallback.
    - `event.action`: separate vendor action field only; avoid duplicate of `rule.name`.
    - `event.category` / `event.type` / `event.kind` / `event.outcome`: never fabricate; retain vendor status/result in a flat vendor field.
    - HTTP: `http.*`, `url.*`, `user_agent.*`.
   - TLS: `tls.*`, `x509.*` where applicable.
   - Threat: `threat.*`, `rule.*`, `file.*` where applicable.
   - Vendor-only fields: keep under vendor namespace or documented flat helper fields.
   - No raw booleans from KV parse corruption.

5. **Patch rule**
    - Smallest working diff.
    - Prefer a direct copy/helper over moving vendor data.
    - No new dependency, no broad refactor.
    - Preserve exact selected raw evidence in `event.original`; retain vendor names, types, nulls, arrays and nesting.
    - Move/delete vendor data only for documented mapping-compatibility quarantine with active-mapping evidence and a tested alias. Traffic raw deletion needs complete parsing, explicit approval and documented storage/forensics trade-off.

6. **Validation loop**
   - Compile parser with Vector VRL CLI.
   - Re-run all representative samples.
   - Required: exit code 0, parsed line count equals input line count, and failure fixtures match their expected statuses and parse errors.
   - Inspect at least one output per log type/module.
   - Apply the parent Step 7.5 validator and baseline comparison; compile alone is not a pass.
   - If same error repeats 3 times: stop, re-read `log-to-vrl.md` relevant concern/reference, change strategy.

7. **Docs update**
   - Every supplied or parser-change sample MUST be copied verbatim into vendor `SAMPLES.md`; executable test fixtures may duplicate it but never replace it.
   - If mapping changed, update vendor `FIELD-MAPPING.md` / `SAMPLES.md` / `changelog.md` when present.
   - If only emergency runtime patch, report skipped docs explicitly.

8. **Finish**
   - Report file changed, mapping fixes, validation command result.
   - Never push without explicit user approval.

## Fast command pattern

```sh
vector vrl --program vrl-parsers/{vendor}/{parser}.vrl --input /tmp/{vendor}-samples.jsonl --print-object --quiet >/tmp/{vendor}.out 2>/tmp/{vendor}.err
printf 'exit=%s\n' $?
grep -c 'parse_error' /tmp/{vendor}.out
wc -l /tmp/{vendor}.out
```

Reference: `log-to-vrl.md` remains the full workflow. This file is the short repair checklist.
