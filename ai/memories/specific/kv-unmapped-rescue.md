# KV unmapped rescue standard

`#vrl_parser` `#kv` `#unmapped_rescue` `#mapping_safety`

Pointer memory. Authoritative details:

- `.ai/workflows/log-to-vrl.md` concern #181
- `.ai/reference/vrl-templates.md` heading "KV Template (Key-Value)"
- `.ai/reference/index-template-guide.md` heading "STANDARD: KV closed-profile rescue fields"

Closed-profile KV parsers follow the FortiGate KV pattern: filter `parse_key_value()` output before root merge, allowlist root fields, save unknown pairs to `unmapped_kv` and missed key names to `unmapped_keys`, then explicitly map both in the index template. A dynamic-profile exception does not replace this closed-profile rescue rule.
