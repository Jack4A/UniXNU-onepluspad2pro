# Reproducing the erhai graphics port

Read [STATUS.txt](STATUS.txt) first. These commands do not install anything.
The root Xiaomi image builder and board.toml are not an erhai image recipe.

Run all compilation on an ARM Mac; the bridge and kernel objects require native
ARM64 Linux on that host. Python 3.11+ is required for the erhai source tools.
The supplied XNU build tree must retain its original absolute compiler-recipe
paths inside Linux (mount it at the path used to build it).

1. Run `python3 tooling/erhai/verify-port.py` and
   `python3 tooling/erhai/prepare-graphics.py`.
2. Provision the licensed macOS SDK and the pinned Rust nightly with rust-src.
   In ARM64 Linux, run `ERHAI_RUST_TOOLCHAIN=nightly-2026-09-05 python3
   tooling/erhai/build-bridge-linux.py`.
3. On the ARM Mac, run `bash tooling/erhai/build-graphics-macos.sh` with the
   upstream recipe's SDK/toolchain environment. It builds Mesa and the frontend,
   checks the bridge/source hashes, signs the bundle and verifies its paths.
4. With `ADRENOMETAL_TREE` pointing to `out/erhai/native-metal`, run
   `python3 tooling/metal/check-turnip-a830-host.py`. This is simulation;
   a passing result is not physical GPU qualification.
5. In ARM64 Linux, stage the GPU with
   `python3 tooling/erhai/stage-gpu.py --firmware-source /path/to/C34-firmware`
   and compile with `tooling/erhai/compile-gpu-linux.py --kernel-tree ...
   --graphics-headers ...`. Firmware hashes are mandatory.
6. Stage the display with `python3 tooling/erhai/stage-display.py`; compile with
   `tooling/erhai/compile-display-linux.py --kernel-tree ...
   --family-abi-headers ... --kernel-cache ...`. Headers and the supplied Apple
   collection must describe the same IOMobileFramebuffer ABI.
7. `tooling/erhai/link-bringup-kc.py --help` lists the explicit external board
   bootstrap inputs. It records their hashes and each module's source. Use a
   fresh output directory. This links a KC, not a whole OS or a flashable image.

The temporary RAM image was assembled privately with the existing erhai board
boot/APFS tooling and licensed OS inputs. The new Project volume replaces the
graphics bundle, removes the old firmware-loader job (firmware is now embedded),
and adds bounded local USB/display observation. It reuses a factory Data seed,
not the tablet's user Data. The profile uses `data-persist=0`, never writes ESP,
and resets after 600 seconds. Native-sized frames use flipping; scaled frames
use the complete fixed-panel fallback. `piano-dpu-clean-skip=0`,
`piano-gpu-cohtest=0`, and `piano-metal-barriers=all` select the first hardware
test. The GMEM colour-fix image removes the earlier `piano-tu-debug=sysmem`
override so it can exercise the repaired GMEM path. Metal policy arguments must
remain inside the user-visible first 1023 bytes of kern.bootargs.

For the two portable board regressions, compile the files in `tests/` on the ARM
Mac with `-std=c++17 -fsanitize=address,undefined`. The scaling test needs include
paths `ports/erhai/display` and `package/NativeGopDisplay`; the managed-page test
needs `ports/erhai/gpu`. Each uses the same helper as the staged kernel driver.

Real acceptance still requires booting the tablet, exercising window resizing,
all DPI presets (including the four screen corners and cursor), unplugging the
debug cable to test a USB mouse, reconnecting it and collecting the bounded log.
Do not install a profile merely because it built or passed the host tests.
