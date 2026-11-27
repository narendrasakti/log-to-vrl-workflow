# Timezone: Storage UTC vs Display vs Business-logic

`#vrl_parser` `#timestamp` `#timezone` `#double_offset`

> **Authoritative source**: `.ai/reference/vrl-syntax-rules.md` § "Storage vs Display" + "Pattern: RFC 3164 bare timestamp — extract raw string"; workflow `.ai/workflows/log-to-vrl.md` concern #58 step (0).

Summary: 3 layer tz yang beda — **Storage** (ES `date`) default UTC benar (parser normalisasi tz sumber); **Display** (Kibana `dateFormat:tz: Asia/Jakarta`) convert SEMUA date field, asumsi tersimpan=UTC; **Business-logic** (office_hours) fixed `Asia/Jakarta`. Display layer NGGAK bisa fix storage salah (global tz). JANGAN convert timestamp tersimpan ke WIB by default (dobel +14h). Exception: documented user/product wall-clock mode boleh simpan `.timestamp`/`.syslog_timestamp`/`.event.created` sebagai wall-clock-as-UTC, never `@timestamp` (OpenShift relay case). ⚠️ Bare RFC3164 dari `parse_syslog` = SERVER-TZ-DEPENDENT (lokal WIB ≠ Docker UTC) → ekstrak string mentah dari `original_msg` + parse eksplisit Asia/Jakarta (portable). Bug case: hsm + sonicwall-email (2026-06-22).
