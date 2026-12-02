#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Apply the recorded macOS base before the eleven Xiaomi frontend fixes."""
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[2]
g = json.loads((root / 'ports/erhai/port.lock.json').read_text())['graphics']
source, destination = map(Path, sys.argv[1:])
patch = root / 'ports/erhai/frontend/0000-macos-frontend-base.patch'
if hashlib.sha256(source.read_bytes()).hexdigest() != g['frontend_source_sha256'] or hashlib.sha256(patch.read_bytes()).hexdigest() != g['frontend_base_patch_sha256']:
    raise SystemExit('Frontend base provenance mismatch')
with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
    staged = Path(tmp) / 'NativeBridgeMetalFrontend.mm'
    staged.write_bytes(source.read_bytes())
    subprocess.run(['patch', '--batch', '--fuzz=0', str(staged), str(patch)], check=True)
    if hashlib.sha256(staged.read_bytes()).hexdigest() != g['frontend_base_sha256']:
        raise SystemExit('Patched macOS frontend base hash mismatch')
    recipe = root / 'out/erhai/k27/scripts/piano-frontend-patch.py'
    result = subprocess.run([sys.executable, str(recipe), str(staged), str(destination)], capture_output=True, text=True, check=True)
    if 'frontend edit skipped' in result.stderr:
        raise SystemExit(result.stderr)
