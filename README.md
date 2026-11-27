# Paket Workflow Log ke VRL

Paket dokumentasi untuk memahami proses pembuatan dan pemeliharaan parser Vector Remap Language (VRL), mulai dari sampel log hingga validasi output dan index template.

## Mulai membaca

1. [Diagram alur](.ai/workflows/log-to-vrl-flowchart.md) — gambaran proses.
2. [Workflow utama](.ai/workflows/log-to-vrl.md) — tahapan, pemeriksaan, dan persyaratan hasil.
3. [Skill log-to-VRL](.ai/skills/log-to-vrl.md) — pola dan panduan pelaksanaan.
4. [Peta referensi berdasarkan format](.ai/reference/read-map.md) — memilih referensi JSON, CEF, KV, syslog, atau CSV.
5. [Perbaikan parser](.ai/workflows/repair-vrl-parser.md) — jalur untuk parser yang sudah ada.

## Isi paket

| Lokasi | Isi |
|---|---|
| [.ai/rules/](.ai/rules/) | Aturan umum dan aturan wajib parser VRL. |
| [.ai/skills/](.ai/skills/) | Skill terkait pembuatan parser. |
| [.ai/workflows/](.ai/workflows/) | Workflow utama, diagram, dan perbaikan parser. |
| [.ai/reference/](.ai/reference/) | Referensi VRL, ECS, template, performa, dan keamanan mapping. |
| [.ai/memories/](.ai/memories/) | Konteks dan kebijakan pendukung dari sumber asli. |
| [.roo/commands/](.roo/commands/) | Launcher Roo untuk workflow terkait. |
| [scripts/](scripts/) | Salinan alat bantu validasi dan penyiapan input. |
| [test-vrl.sh](test-vrl.sh), [validate-vrl-output.py](validate-vrl-output.py) | Alat pengujian dan pemeriksaan output. |

## Batasan paket

- Ini **salinan untuk dibagikan**, bukan sumber utama. Perubahan pada paket tidak otomatis tersinkron dengan sumber asli di workspace.
- File berawalan titik, termasuk folder `.ai` dan `.roo`, dapat tersembunyi saat disalin atau dikompresi. Pastikan keduanya ikut disertakan.
- Paket ini **bukan lingkungan eksekusi mandiri**. Workflow dan alat mengacu pada struktur workspace asli, pustaka parser, fixture, dependensi sistem, serta konfigurasi atau layanan eksternal yang tidak disertakan. Beberapa tautan dan contoh vendor juga mengarah ke luar paket.
- Isi referensi dan konteks dipertahankan dari sumber agar keputusan teknis tidak berubah. Nama, kebijakan internal, dan riwayat di dalamnya perlu ditinjau sebelum dibagikan di luar organisasi.
- Untuk penerapan, gunakan workspace yang sesuai dan periksa mapping indeks aktif sebelum deployment; template baru tidak mengubah indeks yang sudah ada.
