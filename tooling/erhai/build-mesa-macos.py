#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Build the unmodified Xiaomi Mesa stages while the Linux bridge compiles."""
import os
import platform
import subprocess
from pathlib import Path

if platform.system() != 'Darwin' or platform.machine() != 'arm64':
    raise SystemExit('Mesa compilation requires the ARM Mac build host')
root = Path(__file__).resolve().parents[2]
recipe = root / 'tooling/metal/build-turnip-a830.sh'
text = recipe.read_text()
marker = '# 5. The plugin, as the VM'
if text.count(marker) != 1:
    raise SystemExit('Unexpected upstream Mesa/plugin stage boundary')
code = text.split(marker, 1)[0]
env = dict(os.environ, PIANO_K27_TREE=str(root / 'out/erhai/k27'),
           TURNIP_TREE=str(root / 'out/erhai/k27/sources/UniXNU-turnip'),
           PYTHON315=os.environ.get('PYTHON315', os.sys.executable))
# Preserve $0, so the upstream recipe resolves its own repository root.
subprocess.run(['bash', '-c', code, str(recipe)], env=env, check=True)
