# OnePlus Pad 2 Pro port

- Base generic drivers and the complete graphics dependency set on the pinned
  Xiaomi Pad 8 Pro sources. Keep OnePlus hardware adaptations in ports/erhai.
- Read ports/erhai/STATUS.txt before building or describing device support.
- The root board.toml is still Xiaomi's board; never flash its image onto erhai.
- All compilation runs on the contributor-provided ARM Mac. Linux builds run
  in hardware-accelerated ARM64 Linux, not CPU emulation on the local host.
- Do not commit Apple binaries, keys, credentials, device identifiers or calibration.
- Record imported source commits, licenses and hashes. Keep original attribution.
- Report source checks, successful builds, temporary device boots and installed
  device validation separately. A successful build does not establish a hardware fix.
