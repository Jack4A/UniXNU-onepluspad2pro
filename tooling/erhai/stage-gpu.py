#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Stage an erhai GPU source adapter while preserving Xiaomi's NTNL transport.

This prepares sources, not a bootable image. Memory/IRQ platform integration,
kernel policy, panel and input adapters are still required. Optional firmware
inputs must be flat files in --firmware-source and match the C.34 identities.
"""
import argparse
import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PORT = ROOT / 'ports/erhai'


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'out/erhai/gpu-source')
    parser.add_argument('--firmware-source', type=Path)
    args = parser.parse_args()
    subprocess.run(['python3', str(ROOT / 'tooling/erhai/verify-port.py')], check=True)
    destination = args.output.resolve()
    if destination.exists():
        raise SystemExit(f'Refusing existing output directory: {destination}')
    destination.parent.mkdir(parents=True, exist_ok=True)
    firmware = json.loads((PORT / 'gpu-firmware.json').read_text())
    if args.firmware_source:
        for name, spec in firmware['firmware']['files'].items():
            path = args.firmware_source / name
            if not path.is_file() or path.stat().st_size != spec['bytes'] or sha(path) != spec['sha256']:
                raise SystemExit(f'Missing or incorrect C.34 firmware: {name}')
    with tempfile.TemporaryDirectory(prefix='.gpu-stage-', dir=destination.parent) as tmp:
        stage = Path(tmp) / 'source'
        package = stage / 'package'
        package.mkdir(parents=True)
        for folder in ('PianoA830', 'include', 'common'):
            shutil.copytree(ROOT / 'package' / folder, package / folder)
        shutil.copyfile(PORT / 'reference/drivers/soc/gpu/erhai/ErhaiGpuInputs.h',
                        package / 'PianoA830/board/PianoGpuInputs.h')
        shutil.copyfile(PORT / 'gpu-firmware.json', package / 'PianoA830/board/piano-gpu-firmware.json')
        shutil.copyfile(PORT / 'gpu/ManagedPages.h', package / 'PianoA830/adreno830/ErhaiManagedPages.h')
        # Board IRQ and physical-page membership only. The transport, cache
        # operations, DVFS and scheduling remain Xiaomi's implementation.
        patches = sorted((PORT / 'patches').glob('0*.patch'))
        for patch in patches:
            subprocess.run(['patch', '--batch', '--fuzz=0', '-p1', '-d', str(stage), '-i', str(patch)], check=True)
        protected = ['adreno830/NativeAdrenoPublish.cpp', 'adreno830/NativeAdrenoABI.h',
                     'adreno830/A830Dcvs.cpp']
        for name in protected:
            if sha(package / 'PianoA830' / name) != sha(ROOT / 'package/PianoA830' / name):
                raise SystemExit(f'Unexpected generic GPU change: {name}')
        headers = stage / 'generated'
        headers.mkdir()
        lines = ['// Generated from ports/erhai/gpu-firmware.json.', '#pragma once', '#include <stdint.h>']
        images = ['// Generated C.34 GPU firmware, private build input.', '__asm__(".section __DATA,__const\\n"']
        for name, spec in firmware['firmware']['files'].items():
            values = ','.join(f'0x{v:02x}' for v in bytes.fromhex(spec['sha256']))
            lines.append(f'inline constexpr uint8_t PIANO_GPU_FW_{spec["header"]}_SHA256[32]={{{values}}};')
            if args.firmware_source:
                copy = stage / 'firmware' / name
                copy.parent.mkdir(exist_ok=True)
                shutil.copyfile(args.firmware_source / name, copy)
                # The final destination is used because the stage is atomically
                # renamed before compilation. Stage on the target build OS.
                image = destination / 'firmware' / name
                label = '_' + spec['symbol']
                images += [f'    ".p2align 12\\n.globl {label}\\n{label}:\\n.incbin \\"{image}\\"\\n"',
                           f'    ".p2align 3\\n.globl {label}_size\\n{label}_size:\\n.quad {spec["bytes"]}\\n"']
        (headers / 'PianoGpuFirmwarePins.h').write_text('\n'.join(lines) + '\n')
        if args.firmware_source:
            (headers / 'PianoA830Firmware.c').write_text('\n'.join(images + [');', '']))
        report = dict(upstream=json.loads((PORT / 'port.lock.json').read_text())['upstream'],
                      board='erhai', transport='xiaomi-ntnl',
                      hardware_inputs_sha256=sha(package / 'PianoA830/board/PianoGpuInputs.h'),
                      patches={p.name: sha(p) for p in patches}, protected_files_verified=protected,
                      firmware_supplied=bool(args.firmware_source), compiled=False,
                      bootable=False, tested_on_device=False)
        (stage / 'erhai-gpu-stage.json').write_text(json.dumps(report, indent=2) + '\n')
        stage.rename(destination)
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
