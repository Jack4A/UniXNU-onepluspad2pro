#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Compile the Xiaomi GPU with erhai inputs against a supplied XNU build ABI.

The supplied tree provides compiler recipes and kernel headers, never GPU
sources. Produces relocatable objects, not a kernel collection or boot image.
"""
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
p.add_argument('--source', type=Path, default=ROOT / 'out/erhai/gpu-source')
p.add_argument('--graphics-headers', type=Path, required=True)
a = p.parse_args()
os.environ['PIANO_K27_TREE'] = str(a.kernel_tree)
package = a.source / 'package/PianoA830'
driver, board, kits = package / 'adreno830', package / 'board', package / 'kits'
inherited = 'Publish UserClient Submit Ring Vm Memory Cpu SmmuMemory SmmuContext GmuContext GpuContext GmuMemory Timer Pwrup Firmware FirmwareDefaults Sha256 KernelTime'.split()
gen8 = 'Adreno830Status Adreno830Start A830Smmu A830GmuFirmware A830Gmu A830Votes A830Hfi A830Cp A830Zap A830Irq A830Fence A830SelfTest A830PowerState A830Recovery A830Dcvs'.split()
sources = [driver / ('NativeAdreno' + name + '.cpp') for name in inherited]
sources += [driver / (name + '.cpp') for name in gen8]
sources += [driver / 'platform/sm8750' / ('Sm8750' + name + '.c')
            for name in 'GpuPower Rpmh Scm SocInfo AossQmp Llcc Tsens'.split()]
sources += [kits / 'AdrenoPM4/AdrenoPM4.c', *sorted((kits / 'ArmSmmu4K').glob('ArmSmmu4K*.c'))]
sources += [board / name for name in ('PianoA830.cpp', 'PianoA830Board.cpp', 'PianoA830Survey.cpp')]
sources += [a.source / 'generated/PianoA830Firmware.c', ROOT / 'tooling/k27/NativeKextGlue.cpp']
if not sources[-2].is_file():
    raise SystemExit('Pinned firmware must be supplied when staging GPU sources')
includes = [driver, driver / 'platform/sm8750', kits / 'ArmSmmu4K', kits / 'AdrenoPM4',
            board, a.source / 'generated', a.graphics_headers, a.source / 'package/include']
out = ROOT / 'out/erhai/gpu-objects'
command = [sys.executable, ROOT / 'tooling/k27/build-native-kext.py', 'PianoA830', *sources]
command += ['--obj', a.kernel_object_tree, '--out', out]
for directory in includes:
    command += ['-I', directory]
command += ['-D', 'ADRENO830_MACOS']
subprocess.run(list(map(str, command)), check=True)
subprocess.run([sys.executable, str(ROOT / 'tooling/k27/coalesce-weak.py'),
                str(out / 'objects.json'), str(out / 'coalesced')], check=True)

def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

recipes = a.kernel_tree / 'out/x12377/build/xnu' / a.kernel_object_tree / 'DEVELOPMENT_ARM64_BCM2837'
report = dict(architecture=platform.machine(), source_stage=json.loads((a.source / 'erhai-gpu-stage.json').read_text()),
              kernel_abi_recipe_sha256={n: digest(recipes / n) for n in
                                       ('iokit/DEVELOPMENT/IOPlatformExpert.cpo.json', 'bsd/DEVELOPMENT/bsd_init.o.json')},
              objects={q.name: dict(bytes=q.stat().st_size, sha256=digest(q)) for q in sorted(out.glob('*.o'))},
              compiled=True, kernel_collection_linked=False, tested_on_device=False)
(ROOT / 'out/erhai/gpu-build.json').write_text(json.dumps(report, indent=2) + '\n')
print(f'Compiled {len(report["objects"])} erhai GPU objects; kernel collection not linked.')
