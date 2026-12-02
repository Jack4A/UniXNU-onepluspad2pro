#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Stage Xiaomi display code with the attributed erhai panel adaptation."""
import argparse
import hashlib
import json
import shutil
import subprocess
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PORT = ROOT / 'ports/erhai'
p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--output', type=Path, default=ROOT / 'out/erhai/display-source')
a = p.parse_args()
subprocess.run(['python3', str(ROOT / 'tooling/erhai/verify-port.py')], check=True)
out = a.output.resolve()
if out.exists():
    raise SystemExit(f'Refusing existing display source destination: {out}')
out.parent.mkdir(parents=True, exist_ok=True)
with tempfile.TemporaryDirectory(prefix='.display-', dir=out.parent) as tmp:
    stage = Path(tmp) / 'source'
    for name in ['PianoDpu', 'NativeGopDisplay', 'include', 'common', 'PianoDp', 'PianoBacklight', 'PianoTouch']:
        shutil.copytree(ROOT / 'package' / name, stage / 'package' / name)
    patches = sorted((PORT / 'display').glob('*.patch'))
    for patch in patches:
        subprocess.run(['patch', '--batch', '--fuzz=0', '-p1', '-d', str(stage), '-i', str(patch)], check=True)
    shutil.copyfile(PORT / 'display/ErhaiScale.h', stage / 'package/NativeGopDisplay/ErhaiScale.h')
    board = tomllib.loads((PORT / 'reference/boards/erhai/board.toml').read_text())
    gop = tomllib.loads((PORT / 'reference/boards/erhai/gop.toml').read_text())['arm-io']['gop-display']
    panel = board['display']['panel']
    generated = stage / 'generated'
    generated.mkdir()
    lines = ['// SPDX-License-Identifier: BSD-2-Clause-Patent', '#pragma once', '#include <stdint.h>',
             '#define ERHAI_DPU_PANEL_NAME ' + json.dumps(panel['model']), 'namespace pianodpu {']
    for name, key in [('kPanelWidth', 'width'), ('kPanelHeight', 'height'), ('kSplashStride', 'stride')]:
        lines.append(f'constexpr uint32_t {name} = {gop["u32"]["framebuffer-"+key]};')
    for name, key in [('kSplash', 'base'), ('kSplashBytes', 'size')]:
        lines.append(f'constexpr uint64_t {name} = {gop["u64"]["framebuffer-"+key]:#x}ULL;')
    lines += ['struct Mode { unsigned hz, hfp, hsync, hbp, vfp, vsync, vbp; };', 'constexpr Mode kModes[] = {']
    for mode in panel['modes']:
        hfp, hsync, hbp = mode['horizontal_per_link']
        row = (mode['hz'], hfp*2, hsync*2, hbp*2, *mode['vertical'])
        lines.append('  {' + ', '.join(map(str, row)) + '},')
    lines += ['};', '} // namespace pianodpu', '']
    (generated / 'ErhaiDpuBoard.h').write_text('\n'.join(lines))
    report = dict(panel=panel['model'], active=panel['active'], stride=gop['u32']['framebuffer-stride'],
                  source_patches={q.name: hashlib.sha256(q.read_bytes()).hexdigest() for q in patches},
                  scaler_sha256=hashlib.sha256((PORT / 'display/ErhaiScale.h').read_bytes()).hexdigest(),
                  dpi_scaling='bilinear fixed-panel fallback; native-size flip unchanged; device qualification pending',
                  panel_timing='inherited; Xiaomi-specific mode/panel commands disabled',
                  compiled=False, bootable=False, tested_on_device=False)
    (stage / 'erhai-display-stage.json').write_text(json.dumps(report, indent=2) + '\n')
    stage.rename(out)
print(json.dumps(report, indent=2))
