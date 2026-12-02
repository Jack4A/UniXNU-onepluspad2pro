#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Compile staged erhai display drivers against an explicit XNU/family ABI."""
import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if platform.system() != 'Linux' or platform.machine() not in ('aarch64', 'arm64'):
    raise SystemExit('Compilation requires native ARM64 Linux')
p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--kernel-tree', type=Path, required=True)
p.add_argument('--kernel-object-tree', default='native-obj')
p.add_argument('--family-abi-headers', type=Path, required=True)
p.add_argument('--kernel-cache', type=Path, required=True)
p.add_argument('--source', type=Path, default=ROOT / 'out/erhai/display-source')
a = p.parse_args()
os.environ['PIANO_K27_TREE'] = str(a.kernel_tree)
stage = a.source.resolve()
reports = {}
sys.path.insert(0, str(ROOT / 'out/erhai/k27/scripts'))
from fileset_kc import Kernelcache
kc = Kernelcache(a.kernel_cache.read_bytes())
symbols = kc.symbols(kc.macho('com.apple.iokit.IOSurface'))
cache_mode = int(sum(name == '__ZNK9IOSurface12getCacheModeEv' and kind & 0xee == 0x0e
                     for name, kind, _, _, _ in symbols) == 1)
for name, units, defines in [
    ('PianoDpu', ['PianoDpu.cpp', 'DpuFlip.cpp', 'DpuSlices.cpp', 'DpuSnapshot.cpp'], [f'PIANO_DPU_IOSURFACE_CACHE_MODE={cache_mode}']),
    ('NativeGopDisplay', ['NativeGopDisplay.cpp'], ['NATIVE_GOP_IOMFB_ABI=2']),
]:
    out = ROOT / 'out/erhai/display-objects' / name
    sources = [stage / 'package' / name / unit for unit in units] + [ROOT / 'tooling/k27/NativeKextGlue.cpp']
    command = [sys.executable, ROOT / 'tooling/k27/build-native-kext.py', name, *sources,
               '--obj', a.kernel_object_tree, '--out', out,
               '-I', stage / 'generated', '-I', a.family_abi_headers, '-I', stage / 'package/include']
    for define in defines:
        command += ['-D', define]
    subprocess.run(list(map(str, command)), check=True)
    reports[name] = {q.name: hashlib.sha256(q.read_bytes()).hexdigest() for q in sorted(out.glob('*.o'))}
(ROOT / 'out/erhai/display-build.json').write_text(json.dumps(dict(
    source_stage=json.loads((stage / 'erhai-display-stage.json').read_text()), objects=reports,
    iosurface_cache_accessor=cache_mode, kernel_cache_sha256=hashlib.sha256(a.kernel_cache.read_bytes()).hexdigest(),
    compiled=True, kernel_collection_linked=False, tested_on_device=False), indent=2) + '\n')
