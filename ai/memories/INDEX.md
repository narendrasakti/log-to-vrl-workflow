# .ai Knowledge System — Index

Persistent knowledge, organized by priority and purpose.

## Hierarchy (read order)

```
.ai/
├── rules/      → WAJIB (hard constraints, never violate) — read FIRST
├── skills/     → HOW-TO (learned patterns, reusable techniques) — read when workflow matches
├── memories/   → WHAT (context, facts, state info) — read per task
├── workflows/  → WHEN (step-by-step execution order) — triggered by Roo launchers
└── reference/  → DEEP-DIVE (detailed docs, lookup when needed) — read during generation
```

## STEP 0 — Reading Order (MANDATORY)

1. **Read `.ai/rules/global.md`** — always, no exceptions
2. **Read `rules/{task-specific}.md`** — if working on VRL → read `.ai/rules/vrl-parser.md`
3. **Read `skills/{workflow}.md`** — if running a workflow → read matching skill file
4. **Read `.ai/memories/general/`** — all files, every conversation
5. **Read `.ai/memories/specific/`** — files matching current task
6. **Read `.ai/reference/`** — as needed during generation (ECS, templates, syntax, etc.)

---

## Memories

Persistent rules & preferences, mirrored from Cascade memories into plaintext (versioned in git).

**Memories override default behavior.**

---

## General — apply to ALL tasks/conversations

| Memory | Tags | Hook |
|--------|------|------|
| [Communication style preference — GLOBAL RULE](general/communication-style.md) | `global_rule` `communication_style` `critical_thinking` | No empty validation, critical-first, confidence labels, no invented sources, solutif |
| [macOS command compatibility rules](general/macos-command-compat.md) | `macos` `shell` `python` `grep` | No `python3 -c` inline; no `grep -P`; temp-script pattern |
| [NEVER touch notes.txt](general/notes-txt-forbidden.md) | `user_preference` `notes` `forbidden` | notes.txt is user's private scratch pad — never read/edit/write unless asked |
| [Git safety & multi-repo rules](general/git-safety-multi-repo.md) | `git` `safety_rule` `multi_repo` | Never auto-push; per-repo focus; `git status` before commit |
| [Memory creation rules — avoid bloat](general/memory-creation-rules.md) | `global_rule` `memory_policy` `anti_bloat` | Don't duplicate reference docs/workflows; memories only for prefs/safety/infra |
| [Canonical knowledge store — GLOBAL RULE](general/knowledge-stores-sync.md) | `global_rule` `knowledge_sync` `anti_drift` | `.ai/` sumber canonical; Roo hanya adapter/launcher tipis |

## Specific — read when the task matches

| Memory | Applies when | Tags | Hook |
|--------|--------------|------|------|
| [VRL Parser Version Bump & Changelog Rules](specific/vrl-version-bump-changelog.md) | editing any `.vrl` / `index-template-*.json` | `vrl_parser` `versioning` `changelog` | Bump version + Last Updated + changelog.md |
| [Timezone: Storage UTC vs Display vs Business-logic](specific/timezone-storage-vs-display.md) | parser punya timestamp / office-hours | `vrl_parser` `timestamp` `timezone` `double_offset` | Storage UTC, display Kibana tz, jangan convert di parser; bare RFC3164 server-tz-dependent → extract raw string |
| [Preserve nested data over silent drop](specific/preserve-nested-data.md) | parser multi-subtype / nested JSON | `vrl_parser` `nested_json` `mapping` | Nested → namespace (`.alert_data`) + flag mapping_status, jangan del() diam-diam; template deny-by-default + map typed leaf |
| [VRL parser ingest safety](specific/vrl-ingest-safety.md) | editing any VRL parser / index template | `vrl_parser` `ingest_safety` `mapping_compatibility` | Compatibility > ECS purity; no ingest drops; flat fields when active mapping unknown |
| [KV unmapped rescue standard](specific/kv-unmapped-rescue.md) | building/editing closed-profile KV parsers | `vrl_parser` `kv` `unmapped_rescue` `mapping_safety` | Closed KV allowlist preserves unknown pairs in `unmapped_kv` + `unmapped_keys`; FortiGate KV is the pattern |
| [Syslog Primary-Only ECS Mapping (general default)](specific/syslog-primary-only.md) | building/forking any syslog parser | `vrl_parser` `syslog` `ecs_mapping` `template` | Single raw copy in `event.original`; flat default, bounded optional routes, `-other` fallback; fork `_TEMPLATE-syslog.vrl` |

> ⚠️ Missing: **"dsiem-directives repo added to workspace"** memory — belum di-transcribe (no screenshot yet). Likely `general/` (workspace/infra info).
