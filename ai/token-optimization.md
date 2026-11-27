# Token Optimization Guide

> How to get maximum AI assistance with minimum token usage.

## Core Principle: **Read Smart, Generate Lean**

Instead of reading everything upfront, use a **progressive disclosure** approach:
1. Read only what's needed for current decision
2. Lookup details on-demand
3. Use search/filter before bulk reads

---

## 1. Knowledge System Access Pattern

### Current (Expensive) Pattern
```markdown
Step 0: Read ALL knowledge
1. .ai/rules/global.md (16 constraints)
2. .ai/rules/vrl-parser.md (15 constraints)  
3. .ai/skills/log-to-vrl.md (100+ lines)
4. .ai/memories/general/* (5 files)
5. .ai/memories/specific/* (if match)
→ ~8-10% token limit just for setup
```

### Optimized Pattern
```markdown
Step 0: Essential rules only
1. .ai/rules/global.md ← ALWAYS (hard constraints)
2. rules/{task}.md ← IF task-specific rules exist

During workflow:
- Need decision? → skills/{workflow}.md (read relevant section)
- Need code pattern? → .ai/reference/{file}.md (grep + chunk)
- Need context? → memories/{file}.md (pointers only)
→ ~2-3% token limit for setup
```

---

## 2. File Access Strategies

### Strategy 1: Search → Chunk → Read
```bash
# DON'T: Read entire 2000-line file
read_file("workflows/generate-cve-rules.md")

# DO: Search for section, then read chunk
grep("Rule Classification", "workflows/generate-cve-rules.md")
# → finds line 98
read_file("workflows/generate-cve-rules.md", offset=95, limit=20)
```

### Strategy 2: Parallel vs Sequential
```bash
# EXPENSIVE: 5 parallel reads = 5x tokens
parallel:
  - read_file(.ai/rules/global.md)
  - read_file(.ai/rules/vrl-parser.md)
  - read_file(.ai/skills/log-to-vrl.md)
  - read_file(.ai/memories/general/communication-style.md)
  - read_file(.ai/memories/general/git-safety.md)

# CHEAP: Sequential reads when dependencies exist
sequential:
  - read_file(.ai/rules/global.md)
  - if VRL task: read_file(.ai/rules/vrl-parser.md)
  - if decision needed: grep("Field vs Match", .ai/skills/log-to-vrl.md)
```

### Strategy 3: Grep First, Read Second
```bash
# EXPENSIVE: Read all parsers to find pattern
for parser in vrl-parsers/*/*.vrl:
  read_file(parser)

# CHEAP: Search across all parsers
grep("for_each.*nodes", "vrl-parsers/")
# → returns matching files with line numbers
# → then read only relevant files
```

---

## 3. Content Compression Techniques

### Technique 1: Pointer References
Instead of duplicating content, use pointers:

```markdown
## EXPENSIVE: Duplicate rules
### Git Safety Rules
1. NEVER auto-push to GitHub
2. Always git status before commit
3. Only push to correct repo
...

## CHEAP: Pointer pattern
### Git Safety
> See `.ai/rules/global.md` § Safety (#6-9)
```

### Technique 2: Decision Tables
Instead of long explanations, use tables:

```markdown
## EXPENSIVE: Verbose explanation
When you encounter a nested array, you need to consider whether the array contains objects of the same schema or different schemas. If they're the same, you can keep the array as-is. If they're different, you should flatten them...

## CHEAP: Decision table
| Array Type | Decision | Action |
|------------|----------|--------|
| Same schema | Keep as-is | No transformation |
| Different schemas | Flatten | Extract + normalize |
| JSON strings | Keep strings | Don't parse recursively |
```

### Technique 3: Section Headers with Line Numbers
```markdown
## EXPENSIVE: Long file reads
Read entire skills file every time.

## CHEAP: Indexed sections
### .ai/skills/log-to-vrl.md
- Role (lines 8-21)
- Decision Heuristics (lines 25-89)
  - Envelope vs Direct (lines 27-35)
  - Nested Arrays (lines 37-46)
  - Field Pollution (lines 48-57)
- Common Pitfalls (lines 93-99)

→ Read only needed section with offset+limit
```

---

## 4. Workflow Optimization Templates

### Template 1: Minimal Step 0
```markdown
## Step 0: Read Knowledge Base (Optimized)

1. **.ai/rules/global.md** ← ALWAYS (hard constraints)
2. **rules/{task-specific}.md** ← IF exists (e.g. vrl-parser.md)

> Additional knowledge read on-demand:
> - Decision heuristics → skills/{workflow}.md
> - Code patterns → .ai/reference/{file}.md (search first)
> - Context → memories/{file}.md (pointers only)
```

### Template 2: Progressive Disclosure
```markdown
## During Implementation

### Need to decide field mapping?
→ grep("ECS mapping", ".ai/reference/ecs-mapping-philosophy.md")

### Need code pattern?
→ grep("flatten array", ".ai/reference/vrl-templates.md")
→ Read 20 lines around match

### Need rule interpretation?
→ skills/{workflow}.md, Decision Heuristics section
```

### Template 3: Search-First Workflow
```markdown
## Step X: Find Existing Pattern

1. Search: `grep("keyword", "vrl-parsers/")`
2. Review matches (file + line numbers)
3. Read only relevant files: `read_file(file, offset=line-5, limit=15)`
4. Apply pattern
```

---

## 5. Command Reference (Token-Cheap)

| Goal | Command | Token Cost |
|------|---------|------------|
| Find pattern in file | `grep("pattern", "file.md")` | ~0.1% |
| Read N lines | `head -n 20 file.md` | ~0.2% |
| Read from line X | `tail -n +100 file.md \| head -n 20` | ~0.2% |
| Search directory | `find . -name "*.vrl"` | ~0.1% |
| List directory | `ls -la` | ~0.1% |

vs

| Goal | Command | Token Cost |
|------|---------|------------|
| Read entire file | `read_file("file.md")` | ~1-3% |
| Read 5 files in parallel | 5x `read_file()` | ~5-8% |
| Generate 100 lines | AI output | ~1-2% |

---

## 6. Memory System Optimization

### Current Memory Usage
```
.ai/memories/general/
├── communication-style.md (18 lines) → Now pointer to rules/
├── macos-command-compat.md (12 lines) → Now pointer to rules/
├── notes-txt-forbidden.md (6 lines) → Now pointer to rules/
├── git-safety-multi-repo.md (25 lines) → Pointer + repo URLs
└── memory-creation-rules.md (23 lines) → Updated with hierarchy
```

### Optimized Memory Usage
```
.ai/memories/general/
├── communication-style.md (4 lines) ← Pointer only
├── macos-command-compat.md (4 lines) ← Pointer only  
├── notes-txt-forbidden.md (4 lines) ← Pointer only
├── git-safety-multi-repo.md (16 lines) ← Pointer + unique data
└── memory-creation-rules.md (32 lines) ← Hierarchy table
```

**Savings**: ~70% reduction in memory token usage.

---

## 7. Quick Decision Tree

```
Need information?
├─ Is it a hard rule? → .ai/rules/global.md
├─ Is it task-specific rule? → rules/{task}.md
├─ Need to decide HOW/WHEN? → skills/{workflow}.md (search section)
├─ Need code pattern? → .ai/reference/{file}.md (grep first)
└─ Need infra fact? → memories/{file}.md (pointers)
```

---

## 8. Implementation Checklist

When creating new content:

- [ ] Use decision tables instead of long explanations
- [ ] Add line number references for large files
- [ ] Use pointer references instead of duplication
- [ ] Include search patterns for quick lookup
- [ ] Test with grep before bulk reads

When running workflows:

- [ ] Start with .ai/rules/global.md only
- [ ] Read skills/memories on-demand
- [ ] Use grep to locate relevant sections
- [ ] Use offset+limit for targeted reads
- [ ] Avoid parallel reads unless independent

---

## Expected Impact

| Scenario | Before | After | Savings |
|----------|--------|-------|---------|
| Workflow startup | 8-10% | 2-3% | ~70% |
| Finding pattern | 5-8% | 1-2% | ~75% |
| Reference lookup | 3-5% | 0.5-1% | ~80% |
| Memory access | 2-3% | 0.5-1% | ~70% |

**Result**: Same quality assistance, 70-80% less token usage.

---

# Part B — Concrete Plan for This Repo (measured 2026-06-15)

> Part A above is the *method*. Part B applies it to the **actual files**, with real
> sizes and line-indexed lookup targets. Token estimates use `bytes ÷ 4`; `%` is share
> of a 200K context window. **No layer's logic changes** — this only governs *how much
> of each file you pull into context, and when*.

## B0. Where The Tokens Actually Are

The generic plan (Part A) optimizes rules/skills/memories — but those are already tiny.
The real sinks are **the workflow procedure files** and **reference deep-dives**:

| Rank | File | Size | ~Tokens | % of 200K |
|------|------|------|---------|-----------|
| 1 | `.ai/reference/vrl-syntax-rules.md` | 186 KB | ~46.6K | ~23% |
| 2 | `.ai/workflows/log-to-vrl.md` | 162 KB | ~40.6K | ~20% |
| 3 | `.ai/workflows/generate-cve-rules.md` | 105 KB | ~26.3K | ~13% |
| 4 | `.ai/reference/vrl-templates.md` | 49 KB | ~12.2K | ~6% |
| 5 | `.ai/reference/vrl-performance.md` | 39 KB | ~9.8K | ~5% |
| 6 | `.ai/reference/ecs-mapping-philosophy.md` | 32 KB | ~8.0K | ~4% |
| 7 | `.ai/reference/vrl-decision-trees.md` | 22 KB | ~5.4K | ~3% |

> **Takeaway**: reading *one* workflow + *one* reference in full ≈ 40-60% of context
> before any work starts. These four files are where the search→chunk discipline pays off.
> Everything in `rules/`, `skills/`, `memories/` combined is **< 4K tokens** — read those
> in full, don't bother chunking them.

> ⚠️ **The biggest *per-task* leak isn't in this table**: reading **existing parsers as
> models** during `/log-to-vrl`. `vrl-parsers/` holds 81 parsers / 24K lines; one folder
> (`.vrl` + SAMPLES + FIELD-MAPPING) ≈ 32K tokens, and the AI tends to read several. See
> **B6** — the rule is grep-a-pattern + read-a-chunk, and use `vrl-templates.md` as the
> structural model, not other vendors' parsers.

## B1. Per-Layer Token Budget & Read Policy

| Layer | Files | Full-read cost | Policy |
|-------|-------|---------------|--------|
| **rules/** | global (0.46K) + vrl-parser (0.42K) | ~0.9K | **Read in full, always.** Too small + too critical to chunk. |
| **skills/** | log-to-vrl (1.2K), generate-cve-rules (1.6K) | ~1.6K | **Read matching file in full** when its workflow triggers. One file only. |
| **memories/** | general/* (~0.8K total) + specific/* (~0.2K each) | ~1K | **Read all `general/` in full** (tiny). `specific/` only on task match. |
| **workflows/** | 8.2K–40.6K each | up to ~41K | **Read Step 0 + the step you're on.** Use B3 section index — never full-read log-to-vrl or generate-cve-rules. |
| **.ai/reference/** | 1.8K–46.6K each | up to ~46.6K | **Never full-read.** grep concern/section → offset+limit chunk (B3/B4). |

### Startup budget: before vs after

```
OLD (full reads per INDEX.md order, VRL task):
  rules 0.9K + skills 1.2K + memories 1K + workflow log-to-vrl 40.6K
  + reference vrl-syntax 46.6K (when a syntax Q comes up)
  ≈ 90K tokens (~45% of window) before real work

NEW (this plan):
  rules 0.9K + skills 1.2K + memories 1K
  + workflow Step 0 + current step (~2-4K via B3)
  + reference concern-lookup chunks (~0.2K each, on demand)
  ≈ 6-8K tokens (~3-4% of window)
```

→ **~90% reduction at startup**, identical decision quality (same rules, same skills,
same concerns — just fetched precisely instead of bulk-loaded).

## B2. The `concern #N` Lookup Pattern (most important for this repo)

`.ai/reference/vrl-syntax-rules.md` (the #1 sink) and the workflows are **indexed by
`concern #N`**, not just by heading. When a workflow step or skill says *"see concern
#129"*, do **not** read the file — jump straight to it:

```bash
# Find the concern, then read ~25 lines around it
grep -n "concern #129" .ai/reference/vrl-syntax-rules.md      # → e.g. line 230
read_file(".ai/reference/vrl-syntax-rules.md", offset=225, limit=30)
```

```bash
# Don't know which file holds it? Search the canonical knowledge store once:
grep -rn "concern #167" .ai/
```

> Cost: ~0.2K tokens per concern vs ~46.6K to read the file. This single pattern is
> the highest-leverage optimization in the repo.

### Two tiers of concern info — don't confuse them

`log-to-vrl.md` carries **lots of concern references too**, but it does *not* duplicate the
prose. It's a compact, self-indexed catalog; the full code/prose lives in `.ai/reference/`.
So concern lookup is **two-tier**:

| Need | Where | How (token-lean) |
|------|-------|------------------|
| Which concerns relate to my topic? | workflow `🗂️ Concern Index by Topic` (~L322) | read that one ~30-line table |
| One-line summary + solution of concern #N | workflow `Active concerns table` (L365+) | `grep -n '^\| 87 \|' .ai/workflows/log-to-vrl.md` → read that row only |
| Full code pattern / gotcha / examples | `.ai/reference/vrl-syntax-rules.md` | `grep -n "concern #87" .ai/reference/vrl-syntax-rules.md` → chunk |

> So: **topic → workflow topic-index → concern number → grep the row** (summary) **or grep
> reference** (full detail). Never read the 228-line IMPORTANT CONCERNS block whole, and
> never read syntax-rules whole.

**Different scheme per workflow — match the right key:**

| Workflow | Accumulated-knowledge key | List all | Read one |
|----------|---------------------------|----------|----------|
| `log-to-vrl.md` | `concern #N` (topic-indexed + Active concerns table) | `🗂️ Concern Index by Topic` (~L322) | `grep -n '^\| 87 \|' …log-to-vrl.md` |
| `generate-cve-rules.md` | `LL-N` (Lesson Learned, 32 entries) — **no `concern #N`** | `grep -nE '^### LL-' …generate-cve-rules.md` | `grep -n '^### LL-22' …generate-cve-rules.md` |

> CVE rules have **no `concern #N`** — don't grep for one. Its 765-line `Lesson Learned`
> section is the equivalent; list lessons with one grep, read only the LL-N you need.

## B3. Heavy-File Section Index (offset+limit targets)

Line numbers refreshed 2026-06-15 **after** each heavy file got a grep-able `## 📑 Section
Index` block at its top (additive only — zero instruction lines changed). Read the section
you need with `offset≈line-3, limit≈span`. The in-file index is the drift-proof source of
truth (grep heading/`concern #N`); the line numbers below are a fast path. If a file is
edited, re-grep headers (`grep -nE '^#{1,2} ' file`) to refresh — treat numbers as a hint,
not gospel.

### `.ai/workflows/log-to-vrl.md` (~701 lines — read by section, never whole)
| Section | Line |
|---------|------|
| 📑 Section Index | 7 |
| STEP 0 — Read knowledge base | 28 |
| Steps (main procedure) | 40 |
| ↳ Step 7 Auto-Fix Loop | 254 |
| ↳ Step 8 Performance Check | 277 |
| ⚠️ IMPORTANT CONCERNS | 318 |
| ↳ 🗂️ Concern Index by Topic | 322 |
| ↳ Deprecated / Merged concerns | 355 |
| ↳ Active concerns table (`grep '^\| N \|'`) | 365 |
| Reference Files (+ B6 "check existing" tip) | 546 |
| Parser Structure | 569 |
| Output Requirements | 608 |
| ↳ FORBIDDEN Fields/Conversions/Output (#87/#120) | 631–658 |
| Templates | 669 |
| Index Naming | 675 |
| Step 10: Update Docs Checklist | Search heading; line numbers drift |

### `.ai/workflows/generate-cve-rules.md` (~2053 lines — read by section, never whole)

> No `concern #N` here — the accumulated-knowledge analog is **LL-N (Lesson Learned)**.
> Full catalog on demand: `grep -nE '^### LL-' .ai/workflows/generate-cve-rules.md`
> (32 lessons), then read the one row you need (`grep -n '^### LL-22' …`).

| Section | Line |
|---------|------|
| 📑 Section Index | 10 |
| Step 0: Read knowledge base | 39 |
| Workspace Paths | 47 |
| Critical Rules (READ FIRST) | 75 |
| TTP Detection Philosophy | 100 |
| Input Requirements | 201 |
| Rule ID Allocation Scheme | 264 |
| Field-Specificity Rules (Anti-Noise) | 314 |
| Rule Design Patterns | 472 |
| ↳ Patterns P1–P6 | 474–638 |
| XML Template (Gold Standard) | 673 |
| Level Assignment Guide | 914 |
| Workflow Steps | 931 |
| ↳ Steps 0–10 | 933+ |
| Naming Convention | 1202 |
| Quality Checklist (DoD) | 1229 |
| Lesson Learned (Real Bugs) | 1288 |
| ↳ LL-1 … LL-32 (`grep '^### LL-'`) | 1293+ |

### `.ai/reference/vrl-syntax-rules.md` (~4383 lines — grep concern# first; in-file index at top)
| Section | Line |
|---------|------|
| 📑 Section Index | 9 |
| 🔥 VRL Syntax Gotchas | 56 |
| Root Overwrite Anti-Pattern | 159 |
| VRL Performance Patterns | 189 |
| `!` vs no-`!` (concern #129) | 277 |
| Timestamp — Timezone analysis | 355 |
| `.host` → `observer.*` | 857 |
| `object!()`/`array!()` E620 guards | 909–1015 |
| Smart Severity Routing (#54/#87/#91) | 1486 |
| Timezone Assessment (#58) | 1690 |
| Data Fidelity Rule (#87) ⭐ | 2643 |
| Pre-Gen IP/Port Analysis (#88) ⭐ | 2731 |
| Declarative Array+Loop ECS (#92) | 2853 |
| Syslog Header Extraction (#107) | 3728 |
| Timestamp Hierarchy (#108) | 3828 |
| Syslog Routing & Fallback (#125) | 4007 |
| KV Parsing Safety (#142/#143) | 4254–4309 |
| *(60+ concern sections — see in-file 📑 index or `grep -nE '^## ' file`)* | — |

### `.ai/reference/ecs-mapping-philosophy.md` (~773 lines — in-file index at top)
| Section | Line |
|---------|------|
| 📑 Section Index | 9 |
| Filosofi: Analisa → Map → Auto-capture | 28 |
| Map to ECS vs keep vendor namespace | 53 |
| Auto-capture pattern (#129 safe) | 65 |
| `observer.ip` validation | 95 |
| Post-merge field pollution | 119 |
| Post-ECS cleanup (delete dups) | 142 |
| Routing field overwrite (#144) | 235 |
| `host.ip` vs `source/destination.ip` (#134) | 269 |
| Link-local IP filtering (#133) | 293 |
| Commonly Missed ECS Mappings | 316 |
| CEF Custom Fields auto-map | 338 |
| Type/Subtype/Dataset Triplet ⭐ | 420 |
| rule.name + event.action logic | 567 |
| Index Names Deterministic | 753 |

### `.ai/reference/vrl-decision-trees.md` (~530 lines — each tree is self-contained)
| Tree | Line |
|------|------|
| 📑 Section Index | 9 |
| 1 Format Selection | 28 |
| 2 Should I set `.subtype`? | 68 |
| 3 Vendor field → ECS or root? | 135 |
| 4 Timestamp handling | 169 |
| 5 Severity routing | 213 |
| 6 Index name routing | 250 |
| 7 When to use `!` (abort) | 284 |
| 8 Body parsing tier (syslog) | 327 |
| 9 Delete vs preserve raw | 351 |
| 10 New file or update existing | 386 |
| 11 HTTP/protocol mapping | 452 |
| Cross-Reference Index | 514 |

### `.ai/reference/vrl-templates.md` (~1214 lines — grep template name; in-file index at top)
| Template | Line |
|----------|------|
| 📑 Section Index | 5 |
| CEF Template | 19 |
| JSON Template | 194 |
| KV Template | 358 |
| CSV Template | 490 |
| Syslog Templates (3-Tier, #102) | 601 |
| Generic Syslog (Legacy) | 954 |
| Shared Sections (4b-9) | 1095 |

### `.ai/reference/vrl-performance.md` (~1050 lines — perf concerns #81–#118, #142)
| Section | Line |
|---------|------|
| 📑 Section Index | 5 |
| New Parser Logic: Allowed/Conditional/Forbidden | 51 |
| #81 Cache `string!()` | 188 |
| #82 Cache `exists()` | 240 |
| #83 Accumulator (whitelist build) | 279 |
| #84 Single-Pass Key Normalization | 366 |
| #85 Native `parse_*()` over regex | 452 |
| #86 Early `abort` on parse error | 496 |
| Audit Checklist | 581 |
| #112 `compact(string:true)` | 613 |
| #113 Remove snake_case norm | 648 |
| #114 Inline static `for_each` | 721 |
| #115 Regex DFA multi-pattern | 828 |
| #116 Skip `map_values` boolean | 871 |
| #117 `parse_key_value` | 910 |
| #118 Combine `map_values` | 946 |
| #142 KV phantom boolean | 983 |
| Cross-References | 1038 |

## B4. Workflow Run Recipe (token-lean)

```
1. Trigger /workflow → read its Step 0 only (offset 0, limit ~40)
2. Read .ai/rules/global.md + rules/{task}.md (full, ~0.9K)
3. Read skills/{workflow}.md (full, ~1.5K)
4. Read .ai/memories/general/* (full, ~0.8K) + specific/* on match
5. Walk the workflow step-by-step:
     - read CURRENT step's section (B3 line index), not the whole file
     - hit a "concern #N"? → grep + chunk (B2), don't open reference whole
     - need a template? → grep template name in vrl-templates.md (B3)
     - need a decision? → read the ONE decision tree (B3)
     - need to "check existing parsers"? → B6 (grep + chunk, NOT full-read)
6. Generate. Lookup more concerns on demand, never pre-load.
```

## B6. Studying Existing Parsers — the real per-task leak

The workflow correctly says *"check existing parsers first"* (Step 1/2, Reference Files,
concern #103 "cross-check existing for dominant pattern"). The leak is **interpreting that
as "read whole parsers as a style model"** — which is what burns context fastest in
practice, more than any single doc.

### The math (measured 2026-06-15)
- **81 parsers, 24,412 lines** total under `vrl-parsers/`.
- `sentinelone-json.vrl` = 1,030 lines / 55 KB ≈ **13.7K tokens** on its own.
- A vendor folder also carries `SAMPLES.md` + `FIELD-MAPPING.md` + `changelog.md` +
  `index-template-*.json`. SentinelOne's folder ≈ **130 KB ≈ 32K tokens**.
- Reading 2–3 folders "as models" (e.g. cybereason **then** sentinelone) = **60–90K tokens**
  before a line is written — for a *brand-new* log.

### Do this instead

| Goal | ❌ Expensive | ✅ Token-lean |
|------|-------------|--------------|
| Structural model / boilerplate | read a full existing `.vrl` | `.ai/reference/vrl-templates.md` (already the model; B3) |
| A specific pattern (related[] loop, nested flatten, dispatcher) | read whole parser(s) | `grep -rn "for_each" vrl-parsers/*/*.vrl` → read **±15 lines** around ONE match |
| Library check: UPDATE vs CREATE (concern #72) | read parser bodies | `ls vrl-parsers/{vendor}/` + `grep -l "parse_json" vrl-parsers/{vendor}/*.vrl` |
| Field decisions for **this** vendor | read other vendors' FIELD-MAPPING | read only `vrl-parsers/{vendor}/FIELD-MAPPING.md` (its own) |
| "Dominant pattern" across parsers (concern #103) | open many parsers | `grep -rn "<pattern>" vrl-parsers/` → count hits, read 1–2 chunks |

### Hard rules
- **vrl-templates.md is the model, not other vendors' parsers.** Open an existing `.vrl`
  only to copy a *specific* idiom — then read a chunk, never the whole file.
- **Never** read another vendor's `SAMPLES.md` / `FIELD-MAPPING.md` as a model — those are
  that vendor's own data.
- **One match, one chunk.** If `grep -rn` returns 6 files, read the *best* one's ±15 lines,
  not all six.
- The screenshot case (build `related.*` via loop): `grep -rn "for_each" vrl-parsers/*/*.vrl`
  → pick one hit → read ~15 lines. ~0.3K tokens vs ~14K for a full parser.

## B5. Maintenance Note

These line numbers and sizes are a **snapshot (2026-06-15)**. They are a fast path, not a
source of truth — if a section read looks off, re-grep headers (`grep -nE '^#{1,2} ' <file>`)
and trust the grep. Refresh B0/B3 when a heavy file changes materially. This file is a
**plan/index only**: editing it never affects parser, rule, or workflow behavior.
