#!/bin/bash
# Local batch harness. Optional third argument: fresh JSONL artifact path.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
exec python3 - "$SCRIPT_DIR" "$@" <<'PY'
import json
import re
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

root = Path(sys.argv[1])
args = sys.argv[2:]
program = Path(args[0]) if args else root / 'input/parsing.vrl'
source = Path(args[1]) if len(args) > 1 else root / 'input/test-input.json'
artifact = Path(args[2]) if len(args) > 2 else root / 'output.json'
vector = os.environ.get('VECTOR_BIN') or shutil.which('vector') or str(Path.home() / '.vector/bin/vector')
try:
    if artifact.resolve() in (program.resolve(), source.resolve()):
        raise ValueError('Artifact must not overwrite parser or input')
    artifact.write_text('', encoding='utf-8')
    events = []
    for number, line in enumerate(source.read_text(encoding='utf-8').splitlines(), 1):
        if not line.strip():
            continue
        if line.lstrip().startswith(('{', '[')):
            try:
                event = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f'Input line {number}: {exc}') from exc
            if not isinstance(event, dict):
                raise ValueError(f'Input line {number}: expected object; wrap vendor arrays in message')
        else:
            event = {'message': line}
        events.append(event)
    if not events:
        raise ValueError('Zero input events')
    with tempfile.TemporaryDirectory(prefix='test-vrl-') as directory:
        directory = Path(directory)
        inputs = directory / 'input.jsonl'
        inputs.write_text(''.join(json.dumps(e) + '\n' for e in events), encoding='utf-8')
        code = directory / 'parser.vrl'
        code.write_text(program.read_text(encoding='utf-8') + '\n. = {"serialized": encode_json(.)}\n', encoding='utf-8')
        start = time.perf_counter()
        result = subprocess.run([vector, 'vrl', '--program', str(code), '--print-object'], input=inputs.read_text(encoding='utf-8'), capture_output=True, text=True)
        elapsed = time.perf_counter() - start
        print(result.stderr, end='', file=sys.stderr)
        if result.returncode:
            raise ValueError(f'Vector failed ({result.returncode}): {result.stdout}')
        outputs = []
        records = result.stdout.splitlines()
        if len(records) != len(events):
            raise ValueError(f'Execution count mismatch: {len(events)} inputs, {len(records)} results')
        for number, line in enumerate(records, 1):
            # Serialize inside VRL: CLI debug formatting is not lossless for CR/LF or timestamps.
            value = json.loads(json.loads(line)['serialized'])
            members = value if isinstance(value, list) else [value]
            if not members or any(not isinstance(e, dict) for e in members):
                raise ValueError(f'Result {number}: empty batch or non-object event')
            outputs.extend(members)
        artifact.write_text(''.join(json.dumps(e, ensure_ascii=False) + '\n' for e in outputs), encoding='utf-8')
        failures = [e for e in outputs if e.get('parsed_status') == 'failure' or e.get('parse_error') or e.get('parsed_error') or str(e.get('index_name', '')).startswith('failed-parse-')]
        expected = int(os.environ.get('EXPECTED_FAILURES', '0'))
        if len(failures) != expected:
            raise ValueError(f'Semantic failures: expected {expected}, observed {len(failures)}')
        print(f'PASS inputs={len(events)} outputs={len(outputs)} expected_failures={expected}; artifact={artifact}', file=sys.stderr)
        print(f'Batch wall time={elapsed:.6f}s (includes startup/compile/serialization; NOT transform benchmark)', file=sys.stderr)
except (OSError, ValueError, TypeError) as exc:
    print(f'FAIL: {exc}', file=sys.stderr)
    sys.exit(1)
PY
