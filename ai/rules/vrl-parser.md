# VRL Parser Rules

> Hard constraints when working on VRL parsers (.vrl files). Non-negotiable.

## Version Discipline

1. **Every logic change = version bump** — Minor for field mapping/routing changes, major for rewrites. Version lineage is per parser file/format, never vendor-wide: a new `{vendor}-csv.vrl` begins at `1.0` even if `{vendor}-cef.vrl` is already `4.x`.
2. **Always update `Last Updated`** — Today's date in YYYY-MM-DD format.
3. **Always append changelog entry** — New entry at TOP of changelog.md, with `---` separator.

## Output Integrity

4. **Ingest safety beats schema purity** — Parser updates MUST NOT cause Elasticsearch/OpenSearch ingest drops. Never introduce a field type/path change that can conflict with existing indices/templates. If existing mapping is unknown, prefer a new flat `snake_case` field over a nested ECS object path.
5. **No unsafe nested-object rollout** — Do not change a root scalar into an object during rolling updates (e.g. `user_agent` → `user_agent.original`, `host` → `host.name`, `service` → `service.name`, `application` → `application.name`) unless existing index mappings prove the root is already object-compatible or a rollover/reindex plan is explicit.
6. **Template update is not retroactive** — Updating `index-template-*.json` does not fix already-created daily indices. Parser output must remain compatible with the active index mapping, not only the new template.
7. **No semantic interpretation** — Direct copy raw→ECS only. Preserve exact input in `event.original`; vendor fields may be moved/deleted only when required to quarantine mapping-unsafe paths after copying needed values to flat helpers. No `event.outcome`, `event.category`, `event.kind`, static tags. Vendor status/result → flat vendor field (e.g. `alert_status`, `incident_status`), NEVER `event.outcome`.
8. **No field fabrication** — If vendor doesn't provide it, don't invent it.
9. **rule.name from vendor data only** — Never concatenate, never prefix with vendor name.
10. **event.action requires SEPARATE vendor field** — Not duplicate of rule.name.

## Parser Contract

- Preserve exact selected raw bytes in `event.original`. Keep vendor values, JSON types, nesting, literal dotted keys, nulls and arrays. Only documented mapping-compatibility quarantine may rename/encode a field; test each alias. Collector cleanup must not delete vendor IDs or endpoint objects.
- Only unwrap a known structural payload boundary; never recursively parse JSON-looking vendor leaf strings. JSON success requires the expected object shape, not merely successful JSON decoding.
- Batch input must fan out every member using the verified pipeline contract. Without verified fanout, preserve the complete batch and mark it explicitly unsupported (`parsed_status = "failure"`, `parse_error`); never select only the first member or report success.
- Failure metadata must survive: use a success guard, not `abort` (which rolls back event mutations). Canonical failure field pair is `parsed_status` + `parse_error`. `parsed_error` is legacy — it still exists in ~92 live parsers and ~176 index templates, so do NOT rename it in production without a mapping/dashboard/rollover review. New parsers write `parse_error`, and every new or updated `index-template-*.json` MUST map `parse_error` explicitly (`keyword`); otherwise the field lands on dynamic mapping or is dropped by a closed `dynamic:false` profile.
- Network direction requires vendor evidence. Endpoint/observer/collector IP is not automatically `source.ip`; use its truthful role or validated `related.ip`.
- `type`/`subtype` are conditional native vendor fields. No fabricated `event.type`, `event.category`, `event.kind`, or outcome. Resolve raw namespace collisions through explicit collision-safe helpers before enrichment.
- Timestamp precedence (syslog/CEF): valid, timezone-resolved **syslog header time wins** (`.timestamp = .syslog_timestamp`); device event time is the fallback. Rationale: the relay is NTP-synced while device clocks drift and often carry wrong/absent timezone (concern #58), and dsiem correlation windows need one consistent clock across vendors. Skew relay↔device is normally sub-second, so semantic loss is negligible. Preserve both source timestamps — device time stays in `.event.created` (#108), header time in `.syslog_timestamp` (#107); `@timestamp` remains ingestion time. **JSON parsers: device-first** — no relay header exists, so `.timestamp` stays `.event.created` (#121). **Exception (#108)**: if `.syslog_timestamp` is NOT timezone-corrected (e.g. `parse_syslog` K8s hack returning server-local time), omit the override or `.timestamp` inherits the wrong TZ. Missing/invalid header time must not block a valid device fallback. Do not migrate existing production semantics without compatibility review.

## Nested Data

11. **Preserve arrays and nesting** — Add explicit helpers only when needed; do not flatten/delete raw structures by default.
12. **Mapping-unsafe heterogeneous arrays** — Require active-mapping evidence before quarantine. Preserve exact raw; document the specific renamed/encoded path and test its fidelity. No blanket recursive type conversion.
13. **Namespace collisions** — Prefer a new flat enrichment helper; never overwrite vendor data or introduce an incompatible nested root. Moving a raw field requires documented mapping-compatibility quarantine and a tested alias, not merely an ECS naming preference.

## Testing

14. **All samples must parse** — Never skip/simplify user-provided samples.
15. **test-vrl.sh before done** — Parser is not complete until test passes.
16. **Both module types** — If parser handles multiple event types, test ALL of them.

## Git

17. **Only commit to vrl-parsers/ repo** — Never cross-commit to vector-appl-configs or others.
18. **git status first** — Verify correct repo before any commit.
