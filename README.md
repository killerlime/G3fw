# G3fw

Independent firmware and USB updater distribution for compatible original B&Q Station G3 ESP32-S3 MCUs already running the Meshtastic `station-g2` target.

**Experimental, unofficial firmware — not affiliated with Meshtastic or B&Q.** This is not the upstream `station-g3` target, not a full-flash image, and not suitable for blank MCUs or arbitrary ESP32 boards.

## Current build

| Item | Value |
| --- | --- |
| Upstream Meshtastic | 2.8.3.65961e2 |
| Upstream commit | [65961e2cd524f1746e855357c1991a9d3f639892](https://github.com/meshtastic/firmware/tree/65961e2cd524f1746e855357c1991a9d3f639892) |
| PlatformIO target | station-g2 |
| Custom change | SX126X_MAX_POWER 19 → 22 dBm |
| MCU | ESP32-S3, 16 MB flash, 8 MB PSRAM |
| Firmware build | 2026-12-04 |
| USB updater revision | 3 (2026-12-07) |

Firmware application SHA-256:

`225381f7d1fd94e8eb4254b0045fc2dbda265401a9af66bd7c04080997133762`

See [Releases](https://github.com/killerlime/G3fw/releases) for packaged downloads and release status. Always read the included READ-ME.txt and verify checksums before use.

## Compatibility and safety

- Use only on matching original G3 hardware already running station-g2 firmware. The USB updater checks chip, flash/PSRAM, partition layout, existing image integrity and the booted application slot.
- Back up the device first. The updater writes the application only, does not import another node's identity or settings, and requires explicit FLASH confirmation.
- The custom cap is **chip drive before the external PA**, not measured RF output or EIRP. Upstream's lower cap is intended to prevent PA saturation. Use stock settings unless hardware suitability and regional RF limits have been verified. Set transmit power appropriately for the antenna, PA, region and authorization.
- The bundled firmware has prior device verification; the updated reusable wrapper has offline guard checks only, not a new live-device qualification. Use at your own risk.
- Never share full-flash backups, credentials, device keys, private logs, or node-specific configurations.

## Source

The firmware derives from [Meshtastic firmware](https://github.com/meshtastic/firmware), licensed under GPL-3.0. The source patch and exact upstream revision are provided with the package. This repository is a private distribution project, not a replacement for the upstream repository. See the upstream license and notices. Before public redistribution, verify complete corresponding-source availability and all applicable license obligations.

