# .ai/skills/

> **Learned patterns & techniques** — HOW-TO reference, reusable across sessions.

## Purpose

Skills define the **role/persona** the AI takes and the **decision heuristics** it follows when executing a workflow. They are NOT code snippets (those live in `.ai/reference/`).

- **Role** = WHO you are, what you prioritize, how you think
- **Decisions** = WHEN to choose approach A vs B, based on signals in the data

## When to Read

- Read the **matching skill file** when a workflow is triggered
- E.g. running `/log-to-vrl` → read `.ai/skills/log-to-vrl.md`
- Skills complement workflows (WHAT to do) with techniques (HOW to do it well)

## Structure

| File | Linked Workflow | Content |
|------|-----------------|---------|
| `log-to-vrl.md` | `/log-to-vrl` | VRL Parser Engineer — mapping accuracy, ES safety, nested data decisions |
| `generate-cve-rules.md` | `/generate-cve-rules` | Detection Engineer — kill chain coverage, field-first matching, correlation strategy |
| `generate-detection-rules.md` | `/generate-detection-rules` | Wazuh rule writing patterns *(future)* |
| `logstash-to-vector.md` | `/logstash-to-vector` | Logstash→VRL conversion patterns *(future)* |

## Skill File Structure

```markdown
## Role
[WHO you are in this workflow context, priorities, mindset]

## Decision Heuristics
[Signal → Decision tables, organized by topic]

## Common Pitfalls
[What goes wrong from past sessions — behavioral, not code-level]
```

## Hierarchy

```
rules/      → WAJIB (hard constraints, never violate)
skills/     → HOW-TO (learned patterns, reusable techniques)  ← YOU ARE HERE
memories/   → WHAT (context, facts, state info)
.ai/reference/  → DEEP-DIVE (detailed docs, lookup when needed)
workflows/  → WHEN (step-by-step execution order)
```
