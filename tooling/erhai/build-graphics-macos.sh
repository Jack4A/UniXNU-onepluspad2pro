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
python3 - "$D" <<'PY'
import hashlib, json, sys
from pathlib import Path
r = Path(sys.argv[1]); base = r / 'out/erhai'
pins = json.loads((r / 'ports/erhai/port.lock.json').read_text())['graphics']
ready = json.loads((base / 'graphics-sources.json').read_text())
bridge = json.loads((base / 'bridge-build.json').read_text())
for name in ('frontend', 'bridge_runtime'):
    if ready[name] != pins[name]:
        raise SystemExit(f'Unexpected prepared {name}')
if bridge['source_runtime'] != pins['bridge_runtime']:
    raise SystemExit('Bridge source runtime differs from the Xiaomi pin')
p = base / 'k27/out/metal/bridge/libnative_metal_bridge.a'
with p.open('rb') as f:
    digest = hashlib.file_digest(f, 'sha256').hexdigest()
if digest != bridge['artifact_sha256']:
    raise SystemExit('Bridge artifact hash mismatch')
PY
bash "$D/tooling/metal/build-turnip-a830.sh"
python3 - "$D" <<'PY'
import hashlib, json, subprocess, sys
from pathlib import Path
r=Path(sys.argv[1]); b=r/'out/turnip-a830/NativeAdrenoMetal.bundle/Contents/MacOS'
files={}
for p in sorted(b.iterdir()):
    if p.is_file():
        subprocess.run(['codesign', '--verify', str(p)], check=True)
        with p.open('rb') as f:
            digest=hashlib.file_digest(f,'sha256').hexdigest()
        files[p.name]=dict(bytes=p.stat().st_size,sha256=digest)
(r/'out/erhai/graphics-build.json').write_text(json.dumps(dict(
    source_set='Xiaomi pinned stack', architecture='arm64e', files=files,
    tested_on_erhai=False, display_fixed=False, usb_mouse_fixed=False),indent=2)+'\n')
PY
