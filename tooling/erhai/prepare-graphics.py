#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Reconstruct Xiaomi's complete pinned graphics sources without compiling.

Run on the ARM build host before building. Outputs and fetched third-party
sources stay under out/. Existing checkouts at another revision are refused.
"""
import argparse
import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOCK = json.loads((ROOT / 'ports/erhai/port.lock.json').read_text())
G = LOCK['graphics']


def run(*args, **kwargs):
    return subprocess.run([str(v) for v in args], check=True, **kwargs)


def output(*args):
    return subprocess.check_output([str(v) for v in args], text=True).strip()


def checkout(dest, url, commit):
    if (dest / '.git').exists():
        head = subprocess.run(['git', '-C', str(dest), 'rev-parse', '--verify', 'HEAD'], capture_output=True, text=True)
        actual = head.stdout.strip()
        if head.returncode == 0 and actual != commit:
            raise SystemExit(f'Refusing existing {dest}: {actual} != {commit}')
        if head.returncode == 0:
            return
        run('git', '-C', dest, 'remote', 'set-url', 'origin', url)
    else:
        if dest.exists() and any(dest.iterdir()):
            raise SystemExit(f'Refusing nonempty checkout destination {dest}')
        dest.mkdir(parents=True, exist_ok=True)
        run('git', 'init', '-q', dest)
        run('git', '-C', dest, 'remote', 'add', 'origin', url)
    print(f'Fetching {url} at {commit}', flush=True)
    run('git', '-C', dest, 'fetch', '-q', '--depth', '1', 'origin', commit)
    run('git', '-C', dest, 'checkout', '-q', '--detach', commit)


def submodule(parent, path, expected=None, mirror=None):
    row = output('git', '-C', parent, 'ls-tree', 'HEAD', path).split()
    if len(row) != 4 or row[0] != '160000':
        raise SystemExit(f'Not a pinned submodule: {parent}/{path}')
    commit = row[2]
    if expected is not None and commit != expected:
        raise SystemExit(f'{path}: {commit} != required {expected}')
    url = output('git', '-C', parent, 'config', '--blob', 'HEAD:.gitmodules',
                 '--get', f'submodule.{path}.url')
    if mirror is not None:
        url = mirror
    checkout(parent / path, url, commit)
    return commit


def patched_mesa(turnip, k27):
    pins = json.loads((turnip / 'scripts/data/adreno-compiler-inputs.json').read_text())
    if pins['mesa']['commit'] != G['mesa']:
        raise SystemExit('Turnip recipe Mesa revision differs from port lock')
    patches = [turnip / p for p in pins['patches']]
    patches += sorted((k27 / 'patches/mesa-macos').glob('*.patch'))
    if len(patches) != 23:
        raise SystemExit(f'Expected 21+2 base Mesa patches, got {len(patches)}')
    cache = turnip / '.cache'
    cache.mkdir(exist_ok=True)
    dest = cache / 'mesa-work'
    stamp = cache / 'erhai-mesa-base.json'
    identity = hashlib.sha256(G['mesa'].encode() + b''.join(p.read_bytes() for p in patches)).hexdigest()
    if dest.exists():
        recorded = json.loads(stamp.read_text())
        if recorded['identity'] != identity:
            raise SystemExit('Existing Mesa patch identity differs')
        run('git', '-C', dest, 'diff', '--exit-code')
        if output('git', '-C', dest, 'rev-parse', 'HEAD') != G['mesa'] or output('git', '-C', dest, 'write-tree') != recorded['tree']:
            raise SystemExit('Existing Mesa source differs from recorded patched tree')
        return recorded
    with tempfile.TemporaryDirectory(prefix='.mesa-', dir=cache) as tmp:
        source = Path(tmp) / 'source'
        checkout(source, 'https://github.com/Droid-VM/mesa.git', G['mesa'])
        for patch in patches:
            run('git', '-C', source, 'apply', '--index', patch)
        recorded = dict(commit=G['mesa'], identity=identity,
                        tree=output('git', '-C', source, 'write-tree'), base_patch_count=len(patches))
        source.rename(dest)
    stamp.write_text(json.dumps(recorded, indent=2) + '\n')
    return recorded


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'out/erhai')
    args = parser.parse_args()
    base = args.output.resolve()
    base.mkdir(parents=True, exist_ok=True)
    k27 = base / 'k27'
    run('bash', ROOT / 'tooling/k27/fetch-k27-tree.sh', k27)
    if output('git', '-C', k27, 'rev-parse', 'HEAD^{tree}') != G['k27_tree']:
        raise SystemExit('Reconstructed k27 tree differs from Xiaomi pin')
    turnip = k27 / 'sources/UniXNU-turnip'
    checkout(turnip, 'https://github.com/Droid-VM/UniXNU.git', G['turnip_builder'])
    frontend = submodule(turnip, 'drivers/AdrenoMetal', G['frontend'])
    mesa = patched_mesa(turnip, k27)
    sources = json.loads((k27 / 'configs/sources.lock.json').read_text())['sources']['UniXNU']
    unixnu = k27 / 'sources/UniXNU'
    checkout(unixnu, sources['url'], sources['commit'])
    wrapper = submodule(unixnu, 'drivers/NativeMetal', sources['submodules']['drivers/NativeMetal'],
                        G['bridge_wrapper_repository'])
    translator = json.loads((unixnu / 'scripts/data/gpu-metal-vulkan-inputs.json').read_text())['translator']
    if translator['commit'] != G['bridge_runtime']:
        raise SystemExit('Bridge runtime revision differs from Xiaomi pin')
    checkout(unixnu / '.cache/gpu-reference/metal2vulkan',
             'https://github.com/steelbrain/metal2vulkan.git', G['bridge_runtime'])
    # This unused virtgpu ABI is still included while compiling the native Turnip backend.
    submodule(unixnu, 'drivers/NativeAdreno', sources['submodules']['drivers/NativeAdreno'])
    abi = k27 / 'out/x12377/src-gpu/drivers/NativeAdreno'
    abi.mkdir(parents=True, exist_ok=True)
    # Upstream's build-droidvm-gpu.py generates this header via patches 0001-0003;
    # it is not present in the unpatched NativeAdreno submodule.
    with tempfile.TemporaryDirectory(prefix='.virtgpu-abi-', dir=base) as tmp:
        run('git', 'init', '-q', tmp)
        for patch in sorted((k27 / 'patches/droidvm-gpu/NativeAdreno').glob('*.patch')):
            run('git', '-C', tmp, 'apply', '--include=DroidVMVirtgpuABI.h', patch)
        shutil.copyfile(Path(tmp) / 'DroidVMVirtgpuABI.h', abi / 'DroidVMVirtgpuABI.h')
    local_patches = sorted((ROOT / 'tooling/metal/turnip-a830/mesa').glob('*.patch'))
    frontend_patches = sorted((ROOT / 'tooling/metal/turnip-a830/frontend').glob('*.patch'))
    if len(local_patches) + mesa['base_patch_count'] != G['mesa_patch_count'] or len(frontend_patches) != G['frontend_patch_count']:
        raise SystemExit('Xiaomi graphics patch counts differ from the port lock')
    result = dict(k27_tree=G['k27_tree'], frontend=frontend, bridge_wrapper=wrapper,
                  bridge_runtime=G['bridge_runtime'], mesa=mesa,
                  mesa_total_patch_count=G['mesa_patch_count'], frontend_patch_count=len(frontend_patches),
                  compiled=False, tested_on_device=False)
    (base / 'graphics-sources.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2), flush=True)


if __name__ == '__main__':
    main()
