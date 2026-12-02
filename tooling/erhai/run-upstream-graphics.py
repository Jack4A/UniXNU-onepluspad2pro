#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Run Xiaomi's recipe with the recorded source and context-only patch ports."""
import subprocess
from pathlib import Path

root = Path(__file__).resolve().parents[2]
recipe = root / 'tooling/metal/build-turnip-a830.sh'
code = recipe.read_text()
for old, new in [
    ('U=$T/drivers/AdrenoMetal', 'U=$D/out/erhai/native-metal'),
    ('P=$D/tooling/metal/turnip-a830', 'P=$D/out/erhai/graphics-patches'),
    ('python3 "$K/scripts/piano-frontend-patch.py"', 'python3 "$D/tooling/erhai/prepare-frontend.py"'),
    ('-bundle -dead_strip -o "$EXE"', '-bundle -dead_strip -S -o "$EXE"'),
]:
    if code.count(old) != 1:
        raise SystemExit(f'Unexpected upstream graphics recipe: {old}')
    code = code.replace(old, new)
code = code.replace('patch -s ', 'patch --batch --fuzz=0 -s ')
result = subprocess.run(['bash', '-c', code, str(recipe)])
if result.returncode:
    raise SystemExit(f'Graphics recipe failed with status {result.returncode}; see the preceding stage output')
