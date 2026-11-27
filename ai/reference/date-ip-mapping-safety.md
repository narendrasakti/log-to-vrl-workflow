# Date/IP Mapping Safety + Timezone-Aware Parsing

> Lesson learned 2026-06-20 (paloalto-cef). Berlaku untuk **SEMUA parser + index template**.
> Ringkas: [workflow concern #178](../workflows/log-to-vrl.md) · [index-template-guide.md](index-template-guide.md) Red flags.

Tiga aturan independen yang sering muncul bareng di field waktu/IP.

---

## 1. JANGAN assign string mentah ke field bertipe `date`/`ip`

Field date/ip hanya boleh diisi dari hasil parse/validasi yang **sukses**. Kalau gagal → biarkan field **UNSET** (jangan isi string mentah, jangan isi `-`/`N/A`).

```vrl
# ❌ SALAH — string mentah masuk ke field yg template-nya `date`
.high_res_timestamp = _hrt_str

# ✅ BENAR — hanya hasil parse sukses; gagal → unset
# (naif WIB → append offset + %z; parse_timestamp TIDAK punya arg timezone, lihat #3)
_ts, _err = parse_timestamp(_str + " +0700", "%b %d %Y %H:%M:%S %z")
if _err == null { .high_res_timestamp = _ts }
```

**Kenapa fatal:** kalau parser pernah mengirim string mentah, index lama dynamic-map field itu sebagai `text`. Saat template diberi tipe `date`/`ip`, index baru jadi `date`. Hasilnya **field type conflict across indices** — Kibana: *"The type of this field changes across indices"* → field **unusable** untuk aggregation/filter/date-histogram.

Beda dengan `mapper_parsing_exception` (yang nge-drop dokumen saat itu juga): conflict ini **baru kelihatan belakangan** saat query lintas-index, dan nggak nge-drop — cuma bikin field rusak.

---

## 2. `ignore_malformed: true` di SEMUA field `date`/`ip` di index template

```json
"@timestamp":  { "type": "date", "ignore_malformed": true },
"timestamp":   { "type": "date", "ignore_malformed": true },
"source.ip":   { "type": "ip",   "ignore_malformed": true },
"observer.ip": { "type": "ip",   "ignore_malformed": true }
```

**Efek:** satu value jelek → ES **skip field itu saja**, dokumen **tetap masuk**. Tanpa ini, satu value rusak → ES tolak **seluruh dokumen** → "log ga masuk".

Catatan:
- Hanya berlaku untuk index **baru** (rollover/reindex untuk index lama).
- Jaring pengaman — **bukan** pengganti aturan #1.
- Di-rollout fleet-wide 2026-06-20: 82/82 template (719 field).

---

## 3. Timezone-aware parsing — jangan hardcode `Asia/Jakarta`

Urutan keputusan timezone untuk parser apa pun:

> ⚠️ **`parse_timestamp()` VRL cuma terima 2 argumen `(value, format)` — TIDAK ada argumen timezone.**
> Lewat arg ke-3 (mis. `"Asia/Jakarta"` atau `_dev_tz`) → error compile **E106 "too many function
> arguments"**, config Vector gagal load, parser MATI. Cara nentuin tz: **append offset numerik ke
> string lalu parse pakai `%z`**. WIB = fixed `+0700` (no DST), aman. (Bug nyata 2026-06-25:
> paloalto-cef/-csv, sonicwall-email, hsm.)

1. **Timestamp sudah bawa offset** (`Z`, `+07:00`, `%z`) → parse apa adanya pakai `%z`/`%:z`. Paling aman.
2. **Naif tapi log punya field tz** → baca field-nya (nama beda per vendor: PAN CEF `dtz`; lain bisa `tz`/`timezone`/offset di header), pilih offset, append ke string:
   ```vrl
   _dev_off = "+0700"                       # default device-local WIB
   if exists(.dtz) {
       _u = upcase(to_string(.dtz) ?? "")
       if _u == "UTC" || _u == "GMT" { _dev_off = "+0000" }
   }
   _ts, _e = parse_timestamp(_str + " " + _dev_off, "<fmt> %z")
   ```
3. **Naif & tanpa info tz** → asumsi device-local (`+0700`), TULIS di komentar bahwa ini asumsi.

**Office-hours tetap `Asia/Jakarta`** — itu display tz (jam kerja lokal), bukan device tz. Jangan ikut diubah.

**Gejala kalau salah:** `event.created`/`event.start` geser ±7 jam. Contoh: PAN LF v2.0 kirim `dtz=UTC` + `rt=Jun 20 2026 22:20:20` (UTC), tapi parser hardcode Asia/Jakarta → mundur 7 jam.

---

## 4. Space-separated timestamp → normalize ke ISO-8601 dulu (sub-case #178)

Timestamp yang pakai **spasi** antara tanggal & jam (`2026-07-14 07:48:13`) **gagal** di-parse mapping `date` Elasticsearch default (`strict_date_optional_time`) → dokumen di-**drop** kalau tidak dinormalisasi ke ISO-8601 (`T` separator) lebih dulu.

```vrl
# ganti spasi antara date & time jadi "T"
_ts = replace(string!(.some_ts), r'(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}:\d{2})', "$1T$2")
.timestamp, _e = parse_timestamp(_ts, "%Y-%m-%dT%H:%M:%S%.f%:z")
```

Lebih aman: coba `format_timestamp(parse_timestamp!(...))` dengan beberapa format, ATAU set `ignore_malformed: true` (§2) supaya doc tetap masuk walau satu value gagal. **Applied**: gcp-audit v2.3.

## 5. `max_line_bytes` discard + concat salvage (JSON file sources)

**(a) `max_line_bytes` discard = SILENT loss di source-stage.** Vector `type: file` membuang line yang lebih besar dari `max_line_bytes` (default ~100KB) di **stage source — SEBELUM transform** → VRL tidak pernah melihatnya. WARN: `Found line that exceeds max_line_bytes; discarding`. Loss total: tidak masuk index asli, tidak masuk `failed-parse`. **Beda dari failed-parse** (line lolos size tapi payload korup/concat). **Fix**: set `max_line_bytes: 1048576` (1MB) di file source supaya line panjang/concat sampai ke parser. Config ada di box, bukan repo.

```yaml
  00_input_gcp-audit:
    type: file
    include:
      - /var/log/external/gcp/vector-gcp.log
    read_from: end
    max_line_bytes: 1048576
```

**(b) Salvage concat = batas 1 event/line.** Salvage in-parser `split(original_msg, r'\{"insertId":')` + ambil segmen TERAKHIR + re-parse hanya menyelamatkan event TERAKHIR per line; kalau N event nempel dalam 1 line, N-1 pertama tetap hilang. Salvage MITIGASI, bukan CURE — root cure = perbaiki agent (fluent-bit/ops-agent) supaya newline-separate tiap event.

**(c) Polymorphic path quarantine (nested-object-vs-scalar).** Field yang kadang object / kadang scalar (`jsonPayload.payload`, `response.data`) JANGAN ditulis ke nested ECS path bersama → `mapper_parsing_exception` + ingest drop. Pakai `encode_json()` ke string field atau flat `{path}_snake`. Lihat decision matrix concern #137 di [index-template-guide.md](index-template-guide.md).

**Applied**: gcp-audit v2.3–v2.5. Referensi workflow: concern #180.



## 6. Setiap field `date`/`ip` yang di-emit WAJIB dideklarasi di index template

`date_detection: false` + dynamic template `string_fields` (match `*`) = field date/ip
yang tidak dideklarasi jatuh ke `text` + `.keyword`. **Gagal diam-diam**: ingest sukses,
tapi time filter Kibana dan `range` query mati. Baru ketahuan saat Discover error
`Field [x] of type [text] does not support custom formats`.

Field ECS **tidak** otomatis dapat tipe yang benar. ECS cuma spec; Elasticsearch tidak
membacanya. `event.start` itu ECS resmi bertipe `date`, dan tetap jadi `text` karena
tidak dideklarasi (kejadian fortigate 2026.09.12, 3 index, ~25M dokumen).

**Cek otomatis sebelum commit:**

```bash
scripts/check-template-mapping.sh            # semua parser
scripts/check-template-mapping.sh fortigate  # satu parser
scripts/check-template-mapping.sh --self-test   # validasi checker-nya sendiri
```

Exit 1 kalau ada field date/ip yang di-emit VRL tapi tidak ada di index template.

Paling sering kecolongan: `source.ip`, `destination.ip`, `observer.ip`,
`source.nat.ip`, `destination.nat.ip`, `event.start`, `event.end`, `event.created`,
`syslog_timestamp`.

**Dua gaya template — jangan dicampur dalam satu file.** Cek gaya yang dipakai
sebelum menambah field, kalau tidak akan muncul deklarasi ganda:

```json
"source.ip": { "type": "ip" }                          // flat
"source": { "properties": { "ip": { "type": "ip" } } } // nested
```

**Key JSON ganda = bom waktu.** JSON tidak menolak key duplikat; deklarasi
terakhir menang secara senyap. Kalau tipenya beda, dokumen langsung **ditolak
saat ingest**, bukan cuma salah tipe:

```json
"source": { "properties": { "ip": { "type": "ip" } } },
"source": { "type": "keyword" }        // menang -> object ditolak
```

Sudah terjadi di `aws-guardduty` + `aws-securityhub` (template legacy, key
`source`). Checker sekarang memvalidasi ini (`DUP-KEY` / `BAD-JSON`).

**Batas checker (blind spot):** deteksi berbasis grep, bukan AST. Yang tidak terlihat:

- `set!(., [_fld], v)` dengan nama field dari data runtime — mis. `cn1Label` di
  crowdstrike/cyberark jadi nama field. Secara prinsip tak bisa dicek statis;
  kalau nilainya date/ip, andalkan `ignore_malformed` + dynamic template.
- Field date/ip yang tidak lewat fungsi waktu dan namanya tidak berakhiran
  `.ip`/`_ip` — mis. string ISO yang di-assign langsung apa adanya.

---

## Conflict yang SUDAH terjadi

Ubah parser/template **tidak** menghilangkan conflict di index yang sudah ada (mapping index existing immutable). Pilihan:
- **Aging-out** — index harian; tunggu retention/ILM hapus index lama yang tipenya beda.
- **Reindex** ke index baru kalau data lama mau diselamatkan.

---

Verifikasi selalu `vector vrl -i events.ndjson -p parser.vrl -o`. Terkait: [index-template-guide.md](index-template-guide.md), [vrl-syntax-rules.md](vrl-syntax-rules.md) (office-hours type guard).
