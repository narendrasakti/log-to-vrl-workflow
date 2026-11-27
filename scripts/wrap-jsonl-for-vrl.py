#!/usr/bin/env python3
"""
Wrap each line of a JSONL file as {"message": "<original line>"} for VRL parser testing.

WHY: Concern #139 — `test-vrl.sh` auto-wrap (line 64-67) only triggers for non-JSON lines.
JSON parsers that use `string!(.message)` will fail when input lines ARE JSON objects,
because the events get merged at root instead of staying in `.message`.

USE: When testing JSON parsers, run input through this wrapper first.

Usage:
    ./scripts/wrap-jsonl-for-vrl.py input.jsonl > input/test-input-{vendor}.json
    cat raw.json | ./scripts/wrap-jsonl-for-vrl.py - > input/test-input-{vendor}.json

Output: stdout, one wrapped JSON per line.
"""
import json
import sys
import argparse


def main() -> int:
    p = argparse.ArgumentParser(
        description="Wrap each JSONL line as {\"message\": \"<line>\"} for VRL JSON parser testing",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Examples:\n"
        "  ./scripts/wrap-jsonl-for-vrl.py raw.jsonl > input/test-input-cloudflare.json\n"
        "  cat raw.jsonl | ./scripts/wrap-jsonl-for-vrl.py -\n",
    )
    p.add_argument("file", help="Input JSONL file (use '-' for stdin)")
    p.add_argument("--validate", action="store_true",
                   help="Validate each line is valid JSON before wrapping (skip invalid)")
    args = p.parse_args()

    if args.file == "-":
        src = sys.stdin
        close_after = False
    else:
        try:
            src = open(args.file, "r")
            close_after = True
        except FileNotFoundError:
            print(f"File not found: {args.file}", file=sys.stderr)
            return 2

    wrote = 0
    skipped = 0
    try:
        for lineno, line in enumerate(src, start=1):
            line = line.rstrip("\n").rstrip("\r")
            if not line.strip():
                continue
            if args.validate:
                try:
                    json.loads(line)
                except json.JSONDecodeError as e:
                    print(f"  SKIP line {lineno}: invalid JSON ({e})", file=sys.stderr)
                    skipped += 1
                    continue
            print(json.dumps({"message": line}, ensure_ascii=False))
            wrote += 1
    finally:
        if close_after:
            src.close()

    # Print the progress summary to stderr ONLY when stderr is a terminal. If the caller redirects
    # with `2>&1` (e.g. `wrap.py x > out.json 2>&1`), stderr points at the output file — printing the
    # summary there would corrupt the JSON. The isatty() guard makes that footgun impossible while
    # still showing the summary in interactive use. (SKIP warnings above stay unguarded — they are
    # actionable validation output the user must see even when redirected.)
    if sys.stderr.isatty():
        if skipped:
            print(f"Wrapped {wrote} events, skipped {skipped} invalid", file=sys.stderr)
        else:
            print(f"Wrapped {wrote} events", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
