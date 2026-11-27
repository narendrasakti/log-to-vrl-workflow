# Log-to-VRL Workflow

This handoff package documents how to turn vendor logs into Vector Remap Language (VRL) parsers, validate their output, and prepare compatible Elasticsearch or OpenSearch index templates. It includes the workflow, skill, rules, references, Roo launchers, and local validation helpers. It is not a standalone runtime or deployment package.

## Start here

- **Review the process:** Open the [workflow diagram](ai/workflows/log-to-vrl-flowchart.md), then read the [main workflow](ai/workflows/log-to-vrl.md) for the detailed steps and completion criteria.
- **Create or extend a parser:** Use the [main workflow](ai/workflows/log-to-vrl.md), the [VRL parser rules](ai/rules/vrl-parser.md), and the [Log-to-VRL skill](ai/skills/log-to-vrl.md). Use the [reading map](ai/reference/read-map.md) to select references for the input format.
- **Fix an existing parser:** Start with the [repair workflow](ai/workflows/repair-vrl-parser.md). Return to the main workflow when the fix introduces a new format, changes the nested schema or index template, or requires a new mapping decision.

## Workflow at a glance

| Stage | What to do | Evidence to review |
|---|---|---|
| 1. Capture | Resolve the source and product identifier. Preserve every supplied sample verbatim before researching or generating code. | Verified input fixture; missing or invalid input reported rather than silently replaced. |
| 2. Classify and analyze | Check the parser library for existing coverage. Identify the input format and each wrapper layer. Review vendor fields, timestamps, IPs/ports, and nested data. Read the general and format-specific references. | Update-versus-create decision, field and timezone assumptions, and a Concern Resolution Ledger. |
| 3. Implement | Start from the matching scaffold. Add vendor parsing, ECS mappings, and routing. Preserve source data and make failure paths explicit. | Parser with the required sections, bounded routes, and documented mapping choices. |
| 4. Test and review | Run all fixtures locally. Inspect output types, values, field coverage, raw retention, failure routes, and regression results. Benchmark transform performance separately from the functional test run. | Fresh test output, field and performance review, and evidence for each applicable ledger entry. |
| 5. Validate index compatibility | Maintain both legacy and composable templates with matching mapping bodies. Check active mappings and bulk item results where access is available; record blocked checks explicitly. | Both templates, route coverage, and mapping or rollover evidence. A template change does not update existing indices. |
| 6. Document and hand off | Update mapping notes, canonical samples, changelog, and library index as applicable. Retain review output. Do not publish or deploy without approval. | Reviewable parser, templates, documentation, and test evidence. |

## How to use it

### With Roo Code

1. Open the **target project workspace** containing the parser library, input area, and validation tools. For execution, have Vector, Python 3, jq, and Bash available as required by the tools. Use a Vector version compatible with the target runtime.
2. Keep the package directories named `ai` and `roo` for sharing. In the target workspace, place the knowledge files under `ai`, and merge the [Roo launcher files](roo/commands/) into Roo’s `.roo/commands` directory. Review existing files before merging; do not overwrite local configuration blindly.
3. Provide an approved sample file or paste the original log lines. An explicitly supplied source takes precedence. Without one, the workflow checks the [default input location](../input/rawlog-parsing.json) relative to the target workspace. Use representative records for each expected shape. Do not share sensitive logs outside the approved workspace.
4. Select `/log-to-vrl` in Roo and include the source path and vendor/product if known. Example request:

   > /log-to-vrl — Create or update the Acme Gateway parser using the approved sample file in the input directory. Test all supplied records, review the mappings, and report any blocked checks. Do not deploy or push.

5. Review the generated parser, fresh test output, both index templates, mapping notes, and ledger. Local parser success does **not** prove compatibility with the active index. Treat missing access to active mappings or bulk validation as an explicit review gap.

### Without the Roo launcher

Give the assistant or engineer the [main workflow](ai/workflows/log-to-vrl.md) and the exact sample location. Follow the workflow from the target workspace root. For local verification, use the [test runner](test-vrl.sh) to execute the parser, the [output validator](validate-vrl-output.py) to review parsed events, and the [template verifier](scripts/verify_index_templates.py) to check template structure and policy. The main workflow documents the arguments, additional checks, and when to re-run them.

## Reference guide

Start with the reading map. Load its General section plus every applicable format section; hybrid events can require more than one. Use the table below to find the right document without reading the entire reference library.

| Reference | What it is for |
|---|---|
| [read-map.md](ai/reference/read-map.md) | Selects required reference sections and numbered checks by format. |
| [ECS-STANDARD.md](ai/reference/ECS-STANDARD.md) | Defines the project’s Elastic Common Schema (ECS) conventions and mandatory parser output. |
| [ecs-quick-reference.md](ai/reference/ecs-quick-reference.md) | Quick lookup for common ECS fields and mappings. |
| [ecs-mapping-philosophy.md](ai/reference/ecs-mapping-philosophy.md) | Explains when to copy into ECS, retain vendor fields, or avoid inferred semantics. |
| [index-template-guide.md](ai/reference/index-template-guide.md) | Guides legacy and composable templates, route coverage, mapping profiles, and safe rollout. |
| [date-ip-mapping-safety.md](ai/reference/date-ip-mapping-safety.md) | Covers timestamp normalization and IP validation to prevent mapping conflicts and ingest errors. |
| [vrl-templates.md](ai/reference/vrl-templates.md) | Provides format-specific parser scaffolds and shared sections. Start here before writing vendor logic. |
| [vrl-decision-trees.md](ai/reference/vrl-decision-trees.md) | Helps choose parse functions, field mappings, routing, and error-handling patterns. |
| [vrl-reference.md](ai/reference/vrl-reference.md) | General VRL language and function lookup. |
| [vrl-syntax-rules.md](ai/reference/vrl-syntax-rules.md) | Detailed syntax, type handling, compatibility rules, and numbered implementation patterns. |
| [vrl-error-patterns.md](ai/reference/vrl-error-patterns.md) | Helps diagnose common VRL errors and choose documented fixes. |
| [vrl-performance.md](ai/reference/vrl-performance.md) | Covers benchmarking and reducing per-event work without changing output. |
| [vrl-auto-capture.md](ai/reference/vrl-auto-capture.md) | Describes field-capture patterns; apply them subject to the current raw-field preservation rules. |
| [del-without-map-audit.md](ai/reference/del-without-map-audit.md) | Explains how to find vendor fields deleted before their values are preserved or mapped. |
| [concern-gap-analysis.md](ai/reference/concern-gap-analysis.md) | Records gaps in how numbered workflow checks are documented or enforced. Use as audit context, not as a replacement for the rules. |
| [kb-consistency-validation.md](ai/reference/kb-consistency-validation.md) | Checks for conflicting guidance across rules, workflows, references, and templates after a documentation change. |
| [wazuh-vector-parser-template.md](ai/reference/wazuh-vector-parser-template.md) | Provides a starting point for Wazuh-specific Vector parsers. |
| [_TEMPLATE-syslog.vrl](ai/reference/_TEMPLATE-syslog.vrl) | Bundled VRL scaffold for syslog parsing. Check the main workflow for the applicable syslog pattern. |

## Package layout and boundaries

- [Rules](ai/rules/) define constraints; [skills](ai/skills/) explain reusable techniques; [workflows](ai/workflows/) define execution order; [memories](ai/memories/) provide workspace context.
- [Roo commands](roo/commands/) are launchers, not separate copies of the workflow. [Scripts](scripts/) support local fixture preparation and validation.
- The original parser library, live mappings, and production fixtures are not bundled. Links to workspace-only examples may not resolve when the package is shared by itself.
- The package is a snapshot. Changes here do not alter the original workspace. Review internal names and policies before sharing outside the organization.
