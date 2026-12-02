#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Build the Xiaomi frontend's matching source bridge on native ARM64 Linux.

Prepare sources first. Provision the macOS SDK at the reconstructed k27 tree's
toolchains/sdks/MacOSX26.1.sdk. ERHAI_RUST_TOOLCHAIN must name an installed
nightly with rust-src. The erhai-source-v1 profile uses its own translator pin
and AdrenoMetal wrapper, distinct from Xiaomi's documented old prebuilt bridge.
"""
import hashlib
import json
import os
import platform
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if platform.system() != 'Linux' or platform.machine() not in ('aarch64', 'arm64'):
    raise SystemExit('This build requires native ARM64 Linux on the ARM build host')
base = ROOT / 'out/erhai'
pins = json.loads((ROOT / 'ports/erhai/port.lock.json').read_text())['graphics']
prepared = json.loads((base / 'graphics-sources.json').read_text())
if prepared['bridge_runtime'] != pins['bridge_source_runtime'] or prepared['bridge_wrapper'] != pins['bridge_source_wrapper']:
    raise SystemExit('Prepared bridge runtime differs from the port lock')
toolchain = os.environ['ERHAI_RUST_TOOLCHAIN']
script = base / 'k27/scripts/build-metal-bridge-macos.py'
code = script.read_text()
for old_path, new_path in [
    ("UNIXNU = ROOT / 'sources/UniXNU'", "UNIXNU = ROOT / 'sources/UniXNU-turnip'\nMETAL = ROOT.parent / 'native-metal'"),
    ("UNIXNU / 'drivers/NativeMetal/", "METAL / '"),
]:
    if old_path not in code:
        raise SystemExit(f'Unexpected upstream bridge source path: {old_path}')
    code = code.replace(old_path, new_path)
old = "['cargo', '+nightly', 'build'"
if code.count(old) != 1:
    raise SystemExit('Unexpected upstream bridge build command')
code = code.replace(old, "['cargo', " + repr('+' + toolchain) + ", 'build'")
exec(compile(code, str(script), 'exec'), {'__name__': '__main__', '__file__': str(script)})
library = base / 'k27/out/metal/bridge/libnative_metal_bridge.a'
with library.open('rb') as stream:
    digest = hashlib.file_digest(stream, 'sha256').hexdigest()
(base / 'bridge-build.json').write_text(json.dumps(dict(
    source_runtime=pins['bridge_source_runtime'], wrapper=prepared['bridge_wrapper'],
    source_tree=prepared['bridge_source_tree'], source_profile=prepared['bridge_profile'],
    matches_documented_prebuilt_bridge=False,
    toolchain=toolchain, architecture=platform.machine(),
    artifact_bytes=library.stat().st_size, artifact_sha256=digest,
    tested_on_device=False), indent=2) + '\n')
