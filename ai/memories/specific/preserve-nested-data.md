# Preserve nested data over silent drop

`#vrl_parser` `#nested_json` `#mapping` `#anti_silent_drop`

> **Authoritative source**: `.ai/reference/ecs-mapping-philosophy.md` (preserve nested first) + `.ai/reference/index-template-guide.md` (raw nested namespace, dynamic templates); workflow concern #171.

Summary: Parser multi-subtype (mis. google-alert-center `data.@type` beda-beda) — JANGAN `del()` payload mentah setelah map sebagian. Pindah seluruh objek ke namespace nested (`data` → `.alert_data`) → ES dynamic mapping bikin field proper otomatis buat SEMUA subtype, termasuk tipe baru. Subtype baru cukup dipantau lewat `.subtype`/`event.dataset`; jangan bikin flag status terpisah. Prioritas field searchable > ketat ECS; kurasi typed mapping HANYA buat `ip` & `date` (CIDR/range query). ⚠️ Index template WAJIB: `date_detection:false` + `strings_as_keywords` + `total_fields.limit` (deny-by-default, cegah index baru runyam) → tiap date/ip leaf typed WAJIB di-map eksplisit (mis. `login_time`).
