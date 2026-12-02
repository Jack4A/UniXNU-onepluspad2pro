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
        # Apply only the two board IRQ hunks; no GPU transport, Mesa, Metal,
        # cache, DVFS, scheduling or display patches from the OnePlus project.
        patch = PORT / 'patches/0001-optional-scm-irq.patch'
        subprocess.run(['patch', '--batch', '--fuzz=0', '-p1', '-d', str(stage), '-i', str(patch)], check=True)
        protected = ['adreno830/NativeAdrenoPublish.cpp', 'adreno830/NativeAdrenoABI.h',
                     'adreno830/NativeAdrenoCpu.cpp', 'adreno830/A830Dcvs.cpp']
        for name in protected:
            if sha(package / 'PianoA830' / name) != sha(ROOT / 'package/PianoA830' / name):
                raise SystemExit(f'Unexpected generic GPU change: {name}')
        headers = stage / 'generated'
        headers.mkdir()
        lines = ['// Generated from ports/erhai/gpu-firmware.json.', '#pragma once', '#include <stdint.h>']
        for name, spec in firmware['firmware']['files'].items():
            values = ','.join(f'0x{v:02x}' for v in bytes.fromhex(spec['sha256']))
            lines.append(f'inline constexpr uint8_t PIANO_GPU_FW_{spec["header"]}_SHA256[32]={{{values}}};')
            if args.firmware_source:
                copy = stage / 'firmware' / name
                copy.parent.mkdir(exist_ok=True)
                shutil.copyfile(args.firmware_source / name, copy)
        (headers / 'PianoGpuFirmwarePins.h').write_text('\n'.join(lines) + '\n')
        report = dict(upstream=json.loads((PORT / 'port.lock.json').read_text())['upstream'],
                      board='erhai', transport='xiaomi-ntnl',
                      hardware_inputs_sha256=sha(package / 'PianoA830/board/PianoGpuInputs.h'),
                      patch_sha256=sha(patch), protected_files_verified=protected,
                      firmware_supplied=bool(args.firmware_source), compiled=False,
                      bootable=False, tested_on_device=False)
        (stage / 'erhai-gpu-stage.json').write_text(json.dumps(report, indent=2) + '\n')
        stage.rename(destination)
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
