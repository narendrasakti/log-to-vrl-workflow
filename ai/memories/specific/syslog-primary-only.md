# Syslog Parser — Primary-Only ECS Mapping (GENERAL DEFAULT)

**Applies when:** building/forking any **syslog** VRL parser.

**Tags:** `vrl_parser` `syslog` `ecs_mapping` `general_default` `template`

## Rule

Canonical policy lives in `.ai/workflows/log-to-vrl.md` concerns #2, #44, #66, #125, #155, #157.

- Preserve full syslog header + body once in `.event.original`; delete `.message` after capture.
- Default route: `{vendor}`. Optional typed/module routes must be finite; large catalogs use bounded groups.
- Unclassified soft fallback: `{vendor}-other`. Header hard failure: `failed-parse`. Never `-unknown`.
- Emit `.type`, `.subtype`, `rule.name` only from defensible vendor data; never fabricate fallback values.
- Traffic-only raw deletion requires complete parsing, explicit approval, documented storage/forensics trade-off.

## Fork point

Copy **`.ai/reference/_TEMPLATE-syslog.vrl`** → edit 2 boxed `EDIT HERE` zones: ① header regex, ② vendor identity + index name. Everything else is generic boilerplate.

- Template file: `.ai/reference/_TEMPLATE-syslog.vrl`
- Reference implementation: `vrl-parsers/cisco-ftd/cisco-ftd-syslog.vrl` (v1.6)
- Full technical detail: `.ai/reference/vrl-templates.md` § "Primary-Only Syslog Template"
