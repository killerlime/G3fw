# Rebuilding the firmware

This release preserves the exact previously built binary rather than substituting a fresh compile. The build manifest in updater/FIRMWARE-BUILD-MANIFEST.json records the upstream revision, protobuf submodule revision, application, ELF and partition-table checksums.

From a clean Linux build environment:

```bash
git clone --recurse-submodules https://github.com/meshtastic/firmware.git
cd firmware
git checkout 65961e2cd524f1746e855357c1991a9d3f639892
git submodule update --init --recursive
git -C protobufs rev-parse HEAD
# Expected: ae43c7cec224edf58fda36c9611ff4781d59041a
git apply /absolute/path/to/G3fw/updater/22dbm-source.patch
git diff --check
```

Use the pinned upstream PlatformIO configuration and the original build's constraint `pioarduino==6.2.0` (the original build used a pre-populated PlatformIO package cache). Install PlatformIO/toolchain dependencies according to upstream's instructions at the pinned revision, then run `pio run -e station-g2`. Review the output and validate its actual image, dependencies, partition table and power-cap change before replacing any release assets. Build metadata/timestamps and toolchain differences may change the binary hash; a bit-for-bit reproducible build has not been established.

The publishing workflow validates and distributes the archived binary; it does not rebuild it or access hardware.
