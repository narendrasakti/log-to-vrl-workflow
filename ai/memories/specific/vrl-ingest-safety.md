# VRL parser ingest safety

`#vrl_parser` `#ingest_safety` `#mapping_compatibility`

Pointer memory. Authoritative details:

- `.ai/rules/vrl-parser.md` § Output Integrity
- `.ai/reference/index-template-guide.md` § Mapping Profile Selection and § Rolling-update ingest safety
- `.roo/rules/memories-general/vrl-ingest-safety.md`

Default when editing parsers: **compatibility > ECS purity**. Use the authoritative profile-selection rule for closed versus dynamic mappings; keep parser output compatible with active mappings.
