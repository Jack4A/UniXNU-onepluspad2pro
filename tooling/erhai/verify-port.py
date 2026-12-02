#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Check the Xiaomi graphics baseline and imported OnePlus hardware provenance."""
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
lock = json.loads((ROOT / 'ports/erhai/port.lock.json').read_text())
protected = ['package', 'tooling/metal', 'patches', 'configs', 'unixnu.lock', 'board.toml']
subprocess.run(['git', '-C', str(ROOT), 'diff', '--exit-code', lock['upstream']['commit'], '--', *protected], check=True)
for name, spec in lock['reference']['files'].items():
    actual = hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
    if actual != spec['sha256']:
        raise SystemExit(f'Imported reference changed: {name}')
if lock['graphics']['transport'] != 'xiaomi-ntnl' or lock['graphics']['allow_oneplus_graphics_overrides']:
    raise SystemExit('Graphics transport/override policy differs from Xiaomi baseline')
print(f'PASS: Xiaomi graphics baseline unchanged; {len(lock["reference"]["files"])} hardware reference hashes verified.')
