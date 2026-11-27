# .ai — Shared AI Knowledge Hub

Canonical source of truth for all AI platforms in this repo.

## Always-On Bootstrap

At conversation start, every platform must read:

1. `.ai/README.md`
2. `.ai/rules/global.md`
3. `.ai/memories/general/*`

This applies even for normal questions without a workflow.

## Workflow Loading

When a workflow/command runs:

1. Read matching `.ai/workflows/<name>.md`
2. Read matching `.ai/skills/<name>.md` if present
3. Read matching `.ai/rules/<task>.md` if relevant
4. Read `.ai/memories/specific/*` only when relevant
5. Read `.ai/reference/*` only when workflow/skill asks or implementation needs it

## Layers

- `.ai/rules/` — hard constraints
- `.ai/skills/` — role and heuristics
- `.ai/workflows/` — canonical procedures
- `.ai/memories/` — persistent preferences/context
- `.ai/reference/` — technical deep-dive docs/templates
- `.ai/adapters/` — platform-specific boot guidance

## Non-Negotiable

Platform folders contain launchers only. Canonical workflow bodies live only in `.ai/workflows/`.
