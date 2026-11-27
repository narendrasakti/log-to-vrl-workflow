# .ai/rules/

> **Hard constraints** — WAJIB dibaca di awal setiap conversation. NEVER violate.

## Purpose

Rules are non-negotiable constraints that override all other instructions. They define what the AI **must** or **must never** do, regardless of context.

## When to Read

- **Always** — at the start of every conversation, before any work begins
- Rules take precedence over workflows, skills, and references if there's a conflict

## Structure

| File | Scope |
|------|-------|
| `global.md` | Applies to ALL conversations, ALL tasks |
| `vrl-parser.md` | Applies when working on VRL parsers |

## Hierarchy

```
rules/      → WAJIB (hard constraints, never violate)
skills/     → HOW-TO (learned patterns, reusable techniques)
memories/   → WHAT (context, facts, state info)
.ai/reference/  → DEEP-DIVE (detailed docs, lookup when needed)
workflows/  → WHEN (step-by-step execution order)
```
