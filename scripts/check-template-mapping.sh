#!/bin/bash
# Cek parser yang emit field date/ip tapi tidak dideklarasi di index template.
# Field strict (date/ip) yang tidak dideklarasi jatuh ke string_fields -> text,
# dan Kibana time filter / range query mati diam-diam.
#
# Usage: scripts/check-template-mapping.sh [parser-name]
#        scripts/check-template-mapping.sh --self-test
# Exit 1 kalau ada gap. Jalankan sebelum commit parser baru.
#
# Paham dua gaya template:
#   flat   -> "source.ip": { "type": "ip" }
#   nested -> "source": { "properties": { "ip": { "type": "ip" } } }
#
# Paham dua gaya assignment VRL:
#   langsung -> .event.start = parse_timestamp(...)
#   dua-step -> _ts, _err = parse_timestamp(...) ; .event.start = _ts
#
# ponytail: deteksi pakai grep, bukan parse VRL AST. Yang masih lolos:
#   - `set!(., [_fld], v)` dengan nama field dari data runtime (tak bisa statis)
#   - field date/ip yang tidak lewat fungsi waktu dan nama tidak berakhir .ip/_ip
# Kalau false negative mulai sering, ganti ke parser VRL beneran.

cd "$(dirname "$0")/.." || exit 1

TIMEFN='parse_timestamp|from_unix_timestamp|to_timestamp|format_timestamp'
# Jangkar awal-path: `.x` hanya dianggap path baru kalau tidak didahului
# karakter identifier. Tanpa ini `.jsonPayload.ts` salah terbaca jadi `.ts`.
PRE='(^|[^A-Za-z0-9_.])'
PATH_RE='\.[A-Za-z_][A-Za-z0-9_.]*'

# emit_fields <parser-dir> -> daftar field date/ip yang di-emit VRL
emit_fields() {
  local d=$1 vrl
  vrl=$(cat "$d"*.vrl 2>/dev/null) || return

  local strip='s/ *=.*//; s/^[^.]*//; s/^\.//'

  # 1. assign langsung dari fungsi waktu
  printf '%s\n' "$vrl" | grep -oE "$PRE$PATH_RE *= *($TIMEFN)!?\(" | sed -E "$strip"

  # 2. assign lewat variabel: _ts, _err = parse_timestamp(...) ; .x = _ts
  local tsvars v
  tsvars=$(printf '%s\n' "$vrl" \
    | grep -oE "_[a-z0-9_]+(, *_[a-z0-9_]+)? *= *($TIMEFN)!?\(" \
    | sed -E 's/,.*//; s/ *=.*//' | sort -u)
  for v in $tsvars; do
    # boleh diakhiri `}` (pola `if _err == null { .x = _ts }`)
    printf '%s\n' "$vrl" | grep -oE "$PRE$PATH_RE *= *$v *\}? *\$" | sed -E "$strip"
  done

  # 3. heuristik nama: *.ip / *_ip
  printf '%s\n' "$vrl" | grep -oE "$PRE$PATH_RE(\.ip|_ip) *=" | sed -E "$strip"
}

# declared <template-json> <field> -> 0 kalau field ada (flat atau nested)
declared() {
  local tpl=$1 f=$2 root leaf
  printf '%s' "$tpl" | grep -q "\"$f\"" && return 0
  root=${f%%.*}; leaf=${f##*.}
  [ "$root" = "$f" ] && return 1
  # Blok root dibuka di baris yang memuat `"root": {`, ditutup saat indentasi
  # turun ke level root lagi. Leaf boleh berada di baris yang sama (template
  # gaya satu-baris) maupun di baris berikutnya.
  printf '%s' "$tpl" | awk -v r="\"$root\": {" -v l="\"$leaf\":" '
    index($0,r)            { match($0,/[^ ]/); ri=RSTART-1; d=1 }
    d && index($0,l)       { found=1; exit }
    d && !index($0,r)      { match($0,/[^ ]/); if (RSTART-1<=ri) d=0 }
    END { exit !found }'
}

# Key JSON ganda dalam satu template: deklarasi terakhir menang secara senyap.
# Kalau tipenya beda (scalar vs object), dokumen ditolak saat ingest.
dup_keys() {
  local bad=0 d=$1
  python3 - "$d" <<'PY' || bad=1
import collections, glob, json, sys
bad = 0
for f in sorted(glob.glob(f"{sys.argv[1]}index-template-*.json")):
    raw = open(f, encoding="utf-8").read()
    dups = None
    for cand in (raw, "\n".join(raw.split("\n")[1:])):  # baris 1 bisa `PUT _template/x`
        dups = []
        hook = lambda p: (dups.extend(k for k, n in collections.Counter(
            k for k, _ in p).items() if n > 1), dict(p))[1]
        try:
            json.loads(cand, object_pairs_hook=hook)
            break
        except Exception:
            dups = None
    if dups is None:
        print(f"BAD-JSON  {f}"); bad = 1
    elif dups:
        print(f"DUP-KEY   {f}  ->  {', '.join(sorted(set(dups)))}"); bad = 1
sys.exit(bad)
PY
  return $bad
}

run_check() {
  local gap=0 targets d p tpl f
  targets=${1:+vrl-parsers/$1/}
  targets=${targets:-vrl-parsers/*/}

  for d in $targets; do
    dup_keys "$d" || gap=1
    p=$(basename "$d")
    tpl=$(cat "$d"index-template-*.json 2>/dev/null)
    [ -z "$tpl" ] && continue

    for f in $(emit_fields "$d" | sort -u); do
      [ -z "$f" ] && continue
      [ "$f" = "timestamp" ] && continue
      declared "$tpl" "$f" && continue
      echo "GAP  $p  ->  $f  (emit di VRL, tidak ada di index template)"
      gap=1
    done
  done

  [ $gap -eq 0 ] && echo "OK — semua field date/ip yang di-emit sudah dideklarasi."
  return $gap
}

# --- self-test: fixture sintetis, tidak menyentuh parser asli ---
self_test() {
  local fail=0 dir=vrl-parsers/_selftest
  trap 'rm -rf "$dir"' EXIT
  mkdir -p "$dir"

  cat > "$dir/t.vrl" <<'VRL'
.direct = parse_timestamp!(.a, "%F")
_ts, _err = parse_timestamp(string!(.b), "%F")
if _err == null { .event.start = _ts }
.source.ip = .c
if true { .jsonPayload.deep.ts = format_timestamp!(_ts, "%F") }
VRL

  # 1. template kosong -> ketiga field harus kedeteksi
  cat > "$dir/index-template-selftest.json" <<'J'
{ "mappings": { "properties": { "@timestamp": { "type": "date" } } } }
J
  local out; out=$(run_check _selftest)
  for f in direct event.start source.ip jsonPayload.deep.ts; do
    printf '%s' "$out" | grep -q "  $f  " \
      && echo "SELF-TEST OK:   $f terdeteksi saat absen" \
      || { echo "SELF-TEST FAIL: $f TIDAK terdeteksi saat absen"; fail=1; }
  done

  # nama path tidak boleh terpotong jadi segmen belakangnya
  printf '%s' "$out" | grep -qE '  ts  |  deep\.ts  ' \
    && { echo "SELF-TEST FAIL: path terpotong (ts/deep.ts)"; fail=1; } \
    || echo "SELF-TEST OK:   path tidak terpotong"

  # 2. template lengkap (campur flat + nested) -> harus OK
  cat > "$dir/index-template-selftest.json" <<'J'
{ "mappings": { "properties": {
        "direct": { "type": "date" },
        "event.start": { "type": "date" },
        "jsonPayload.deep.ts": { "type": "date" },
        "source": { "properties": { "ip": { "type": "ip" } } }
} } }
J
  if run_check _selftest >/dev/null; then
    echo "SELF-TEST OK:   tidak ada false positive saat lengkap"
  else
    echo "SELF-TEST FAIL: false positive padahal semua dideklarasi"; fail=1
  fi

  # 3. key ganda dalam satu template -> harus ketangkep
  cat > "$dir/index-template-selftest.json" <<'J'
{ "mappings": { "properties": {
        "direct": { "type": "date", "ignore_malformed": true },
        "event.start": { "type": "date", "ignore_malformed": true },
        "jsonPayload.deep.ts": { "type": "date", "ignore_malformed": true },
        "source": { "properties": { "ip": { "type": "ip" } } },
        "source": { "type": "keyword" }
} } }
J
  if run_check _selftest 2>/dev/null | grep -q '^DUP-KEY'; then
    echo "SELF-TEST OK:   key ganda terdeteksi"
  else
    echo "SELF-TEST FAIL: key ganda TIDAK terdeteksi"; fail=1
  fi

  rm -rf "$dir"; trap - EXIT
  return $fail
}

[ "$1" = "--self-test" ] && { self_test; exit $?; }
run_check "$1"
exit $?
