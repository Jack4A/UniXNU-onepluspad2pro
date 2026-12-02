#!/bin/bash
# SPDX-License-Identifier: BSD-2-Clause-Patent
# Rebuild the unmodified Xiaomi bundle on the ARM Mac after the ARM Linux bridge.
set -euo pipefail
if [ "$(uname -s)" != Darwin ] || [ "$(uname -m)" != arm64 ]; then
  echo 'This build requires the contributor-provided ARM Mac' >&2
  exit 1
fi
D=$(cd "$(dirname "$0")/../.." && pwd)
export PIANO_K27_TREE="$D/out/erhai/k27"
export TURNIP_TREE="$PIANO_K27_TREE/sources/UniXNU-turnip"
export PYTHON315=${PYTHON315:-$(command -v python3)}
export PIANO_A830_RELINK=1
python3 "$D/tooling/erhai/verify-port.py"
python3 - "$D" <<'PY'
import hashlib, json, sys
from pathlib import Path
r = Path(sys.argv[1]); base = r / 'out/erhai'
pins = json.loads((r / 'ports/erhai/port.lock.json').read_text())['graphics']
ready = json.loads((base / 'graphics-sources.json').read_text())
bridge = json.loads((base / 'bridge-build.json').read_text())
if ready['frontend'] != pins['frontend_source'] or ready['bridge_runtime'] != pins['bridge_source_runtime']:
    raise SystemExit('Unexpected frontend or bridge runtime')
if ready.get('mesa_extra_patches') != pins.get('mesa_extra_patches') or ready['mesa_total_patch_count'] != pins['mesa_patch_count']:
    raise SystemExit('Prepared Mesa fixes differ from the port lock')
if bridge['source_runtime'] != pins['bridge_source_runtime'] or bridge['wrapper'] != pins['bridge_source_wrapper']:
    raise SystemExit('Bridge source runtime differs from the Xiaomi pin')
p = base / 'k27/out/metal/bridge/libnative_metal_bridge.a'
with p.open('rb') as f:
    digest = hashlib.file_digest(f, 'sha256').hexdigest()
if digest != bridge['artifact_sha256']:
    raise SystemExit('Bridge artifact hash mismatch')
PY
python3 "$D/tooling/erhai/run-upstream-graphics.py"
python3 - "$D" <<'PY'
import hashlib, json, subprocess, sys
from pathlib import Path
r=Path(sys.argv[1]); b=r/'out/turnip-a830/NativeAdrenoMetal.bundle/Contents/MacOS'
g=json.loads((r/'ports/erhai/port.lock.json').read_text())['graphics']
if hashlib.sha256((r/'out/turnip-a830/plugin/frontend.mm').read_bytes()).hexdigest()!=g['frontend_final_sha256']:
    raise SystemExit('Final frontend source hash differs from the qualified port recipe')
bundle=b.parent.parent
subprocess.run(['codesign', '--force', '--sign', '-', str(bundle)], check=True)
subprocess.run(['codesign', '--verify', '--deep', '--strict', str(bundle)], check=True)
subprocess.run([sys.executable, str(r/'tooling/metal/check-bundle-paths.py'), str(bundle), '--checkout', str(r)], check=True)
files={}
for p in sorted(b.iterdir()):
    if p.is_file():
        subprocess.run(['codesign', '--verify', str(p)], check=True)
        with p.open('rb') as f:
            digest=hashlib.file_digest(f,'sha256').hexdigest()
        files[p.name]=dict(bytes=p.stat().st_size,sha256=digest)
(r/'out/erhai/graphics-build.json').write_text(json.dumps(dict(
    source_set='Xiaomi frontend fixes with reconstructed macOS base and matching source bridge',
    frontend=g['frontend_source'], bridge_runtime=g['bridge_source_runtime'],
    mesa_extra_patches=g['mesa_extra_patches'],
    matches_documented_prebuilt_bridge=False, architecture='arm64e', files=files,
    tested_on_erhai=False, display_fixed=False, usb_mouse_fixed=False),indent=2)+'\n')
PY
