# Knowledge-Base Consistency Validation

Use this gate whenever a workflow, rule, reference, template, or memory is added or changed.

## Authority Order

Resolve conflicts using this order:

1. `.ai/rules/` — hard constraints.
2. `.ai/workflows/` — canonical procedure.
3. `.ai/reference/` and executable templates — technical implementation.
4. `.ai/skills/` — heuristics.
5. `.ai/memories/` — context and thin pointers only.

A lower layer cannot override a higher layer. Conflicts within the same layer require evidence or user decision.

## Validation Scope

Review the changed statement plus every dependent summary, example, template, checklist, and output contract. Detect:

- contradictory requirements or examples;
- stale policy or deprecated behavior presented as current;
- workflow/reference/template behavior mismatch;
- logic errors, impossible conditions, unreachable steps, circular instructions;
- unsafe ambiguity affecting security, data loss, ingest, schema, compatibility, or output behavior;
- duplicated authority with diverging wording;
- incomplete propagation after a canonical change.

Text search is insufficient. Compare meaning, defaults, exceptions, fallback behavior, and executable outcomes.

## Decision Procedure

1. Identify the exact conflicting statements and their layers.
2. Trace the executable consequence of each interpretation.
3. Check repository evidence, tests, official specifications, and active constraints.
4. Classify the finding:
   - **Proven defect** — one resolution follows authority and evidence.
   - **Ambiguous decision** — multiple valid resolutions remain.
   - **Unverified suspicion** — evidence is incomplete; no behavior change yet.
5. Resolve:
   - Proven defect: patch directly.
   - Ambiguous decision: research first; present options, impact, recommendation; ask the user only for the unresolved decision.
   - Unverified suspicion: document evidence needed; ask only when the missing evidence blocks safe progress.
6. Patch the root authority first, then executable templates, dependent references, workflow summaries, and memory pointers.
7. Re-run semantic review and targeted searches. Confirm no stale opposite behavior remains.

## Mandatory User Escalation

Stop and ask before choosing when the unresolved decision changes:

- security or access control;
- deletion, retention, or irreversible data handling;
- ingest availability or mapping compatibility;
- public/output schema or routing behavior;
- precedence between equally authoritative policies;
- business semantics unsupported by evidence.

Do not ask about deterministic syntax errors, stale summaries, or contradictions with a clear authoritative resolution.

## Patch Completeness Checklist

- [ ] Canonical source corrected.
- [ ] Executable templates/examples aligned.
- [ ] Workflow invocation/checklist aligned.
- [ ] Read-map/index summaries aligned.
- [ ] Memory remains a thin, current pointer.
- [ ] Opposite and deprecated wording searched contextually.
- [ ] Conflict markers absent.
- [ ] Validation evidence recorded in the completion report.

A finding is closed only after root-cause repair and propagation checks pass. Do not add a new concern, memory, script, or abstraction when an existing canonical section can hold the fix.
