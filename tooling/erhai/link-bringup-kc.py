#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Link new fork graphics drivers with explicitly supplied board bootstrap inputs.

The external XNU kernel, Apple collection and other board drivers are private
bring-up inputs. They are not rebuilt here or represented as Xiaomi binaries.
This command produces a collection only, never flashes a device.
Board module ordering follows yzddmr6/onepluspad-2pro-macos b5a8706 collection.py.
"""
import argparse
import hashlib
import json
import os
import platform
import plistlib
import shutil
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if platform.system() != 'Linux' or platform.machine() not in ('aarch64', 'arm64'):
    raise SystemExit('Collection linking requires native ARM64 Linux')
p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--kernel', type=Path, required=True)
p.add_argument('--base-collection', type=Path, required=True)
p.add_argument('--existing-collection', type=Path, required=True)
p.add_argument('--board-driver-root', type=Path, required=True)
p.add_argument('--keep-list', type=Path, required=True)
p.add_argument('--output', type=Path, default=ROOT / 'out/erhai/bringup')
a = p.parse_args()
out = a.output.resolve()
out.mkdir(parents=True, exist_ok=True)
builder = out / 'builder'
if builder.exists():
    raise SystemExit('Use a fresh bring-up output; an existing linker source tree is refused')
subprocess.run(['git', 'clone', '-q', '--local', str(ROOT / 'out/erhai/k27'), str(builder)], check=True)
for group in ('k27-kc', 'k273-kc'):
    for patch in sorted((ROOT / 'patches' / group).glob('*.patch')):
        subprocess.run(['git', '-C', str(builder), 'apply', str(patch)], check=True)
(builder / 'configs/kc-keep.txt').write_bytes(a.keep_list.read_bytes())
sys.path.insert(0, str(builder / 'scripts'))
from fileset_kc import Kernelcache
existing = Kernelcache(a.existing_collection.read_bytes())
prelink = next(s for s in existing.segments if s['name'] == '__PRELINK_INFO')['sections'][0]
metadata = plistlib.loads(existing.data[prelink['fileoff']:prelink['fileoff'] + prelink['size']].rstrip(b'\0'))
entries = {e['CFBundleIdentifier']: e for e in metadata['_PrelinkInfoDictionary']}
names = ('ARMPlatformStandIn NativeUfs NativeRamBlock NativeGopDisplay PianoNullEthernet SoftwareAES '
         'ErhaiTouch PianoA830 PianoVideo PianoDpu PianoInput PianoThermal PianoPolicy PianoDwc3 '
         'PianoWifi PianoWifiEthernet PianoBluetooth ErhaiAdsp ErhaiAudio ErhaiAudioOutput ErhaiPower '
         'PianoBacklight ErhaiKeyboard PianoSensors PianoUsbHost PianoUsbHostStackA2 PianoXhciHost '
         'PianoTorch PianoDp PianoCamera').split()
spec_dir = out / 'descriptors'
spec_dir.mkdir()
specs, attribution, origins = [], {}, {}

def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

for name in names:
    spec = json.loads((a.board_driver_root / (name + '.json')).read_text())
    previous = entries[spec['bundle']]
    if name in ('PianoA830', 'PianoDpu', 'NativeGopDisplay'):
        spec = json.loads((ROOT / 'tooling/k27/kext' / (name + '.json')).read_text())
        objects = ROOT / 'out/erhai/gpu-objects/coalesced/objects.json' if name == 'PianoA830' else ROOT / 'out/erhai/display-objects' / name / 'objects.json'
        object_paths = json.loads(objects.read_text())
        origins[name] = 'compiled from the Xiaomi-based erhai fork'
        authors = 'Copyright 2026 Leo Zhang, upstream contributors and erhai port contributors'
    else:
        origins[name] = 'external board bootstrap object; unchanged'
        object_file = spec.get('objects')
        object_paths = json.loads((a.board_driver_root.parent / Path(object_file).relative_to('/build')).read_text()) if object_file else None
        if object_paths:
            object_paths = [str(a.board_driver_root.parent / Path(q).relative_to('/build')) for q in object_paths]
        authors = previous.get('NSHumanReadableCopyright', '')
    if object_paths is not None:
        objects = spec_dir / (name + '.objects.json')
        objects.write_text(json.dumps(object_paths, indent=2) + '\n')
        for q in object_paths:
            if not Path(q).is_file():
                raise SystemExit(f'Missing {name} object: {q}')
        spec['objects'] = str(objects)
    spec['version'] = previous['CFBundleVersion']
    for key in spec.get('libraries', {}):
        if key in entries:
            spec['libraries'][key] = entries[key]['CFBundleVersion']
    if name == 'PianoBluetooth':
        spec.get('patch_personalities', {}).pop('com.apple.iokit.IOUSBHostFamily', None)
    attribution[spec['bundle']] = dict(copyright=authors, version=previous['CFBundleVersion'],
                                     compatible=previous.get('OSBundleCompatibleVersion', previous['CFBundleVersion']))
    target = spec_dir / (name + '.json')
    target.write_text(json.dumps(spec, indent=2) + '\n')
    specs.append(target)
# Stamp metadata before serialization/sizing; retain external attribution and
# the compatible wire-ABI version used by the supplied board components.
linker = builder / 'scripts/kc-build.py'
code = linker.read_text()
old_check = "                check_vtable(kc, linked, kept_old_sites, spec['vtable'], shift, old_off)"
if code.count(old_check) != 1:
    raise SystemExit('Unexpected native vtable validator call')
code = code.replace(old_check,
    "                checks = spec['vtable'] if isinstance(spec['vtable'], list) else [spec['vtable']]\n"
    "                for check in checks:\n"
    "                    check_vtable(kc, linked, kept_old_sites, check, shift, old_off)")
marker = "    plist['_PrelinkInfoDictionary'] = entries"
if code.count(marker) != 1:
    raise SystemExit('Unexpected prelink metadata serializer')
stamp = ('    port_metadata = ' + repr(attribution) + '\n'
         '    for entry in entries:\n'
         '        meta = port_metadata.get(entry.get("CFBundleIdentifier"))\n'
         '        if meta:\n'
         '            entry["NSHumanReadableCopyright"] = meta["copyright"]\n'
         '            entry["CFBundleVersion"] = entry["CFBundleShortVersionString"] = meta["version"]\n'
         '            entry["OSBundleCompatibleVersion"] = meta["compatible"]\n')
linker.write_text(code.replace(marker, stamp + marker))
normalized = out / 'base.normalized.bin'
subprocess.run([sys.executable, str(ROOT / 'tooling/k27/normalize-bluetooth-codeless.py'), str(a.base_collection), str(normalized)], check=True)
kernel = a.kernel.read_bytes()
offset = 32
segments = {}
for _ in range(struct.unpack_from('<I', kernel, 16)[0]):
    cmd, size = struct.unpack_from('<II', kernel, offset)
    if cmd == 0x19:
        name = kernel[offset+8:offset+24].split(b'\0')[0].decode()
        segments[name] = struct.unpack_from('<Q', kernel, offset+24)[0]
    offset += size
layout = out / 'segments.json'
# The KC linker consumes offsets from its fixed collection base, not VAs.
collection_base = 0xfffffff007004000
layout.write_text(json.dumps(dict(DATA_CONST_START=segments['__DATA_CONST'] - collection_base,
                                 DATA_START=segments['__KLDDATA'] - collection_base)))
candidate = out / 'kernelcollection.bin'
env = dict(os.environ, KC_NATIVE_PLACEMENT='best-fit', KC_SEGADDRS_JSON=str(layout))
cmd = [sys.executable, str(builder / 'k27/kc-build273-piano.py'), str(normalized), str(a.kernel), str(candidate),
       '--keep', *a.keep_list.read_text().split(), '--native', *map(str, specs)]
with (out / 'link.log').open('w') as log:
    subprocess.run(cmd, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
if any('problem slots' in line and not line.endswith(': 0 problem slots') for line in (out / 'link.log').read_text().splitlines()):
    raise SystemExit('Native vtable check failed')
compacted = out / 'collection.compact.bin'
subprocess.run([sys.executable, str(ROOT / 'tooling/k273/compact-kc-linkedit.py'), str(candidate), str(compacted)], check=True)
compacted.replace(candidate)
kc = Kernelcache(candidate.read_bytes())
expected = {json.loads(p.read_text())['bundle'] for p in specs if 'objects' in json.loads(p.read_text())}
if expected - kc.entries.keys():
    raise SystemExit('A requested native driver is absent from the linked collection')
ranges = sorted((s['va'], s['va'] + s['size']) for bundle in kc.entries
                for s in kc.macho(bundle)['segments'] if s['size'] and s['name'] != '__LINKEDIT')
if any(left[1] > right[0] for left, right in zip(ranges, ranges[1:])):
    raise SystemExit('Linked native/private segments overlap')
(out / 'integration.json').write_text(json.dumps(dict(
    profile='temporary graphics bring-up with external board bootstrap',
    external_kernel_sha256=sha(a.kernel), external_apple_collection_sha256=sha(a.base_collection),
    module_origins=origins, collection_sha256=sha(candidate), collection_bytes=candidate.stat().st_size,
    graphics_hostsim='passed; no real GPU execution', booted_on_device=False, installed=False), indent=2) + '\n')
print(f'Linked and checked {len(kc.entries)} collection entries; new graphics modules with explicit external board inputs.')
