## G3fw — Meshtastic 2.8.3.65961e2 (USB updater r3)

Unofficial experimental release for the original B&Q G3 ESP32-S3 MCU (16 MB flash, 8 MB PSRAM) **already running station-g2 firmware**. This is not the upstream station-g3 target or a full-flash image.

- Firmware built December 4, 2026; USB wrapper revision 3 dated December 7, 2026.
- Upstream commit [65961e2cd524f1746e855357c1991a9d3f639892](https://github.com/meshtastic/firmware/tree/65961e2cd524f1746e855357c1991a9d3f639892).
- One firmware source change: SX126X_MAX_POWER from 19 to 22 dBm in the station-g2 variant.
- Application-only USB update with compatibility checks, private backup and explicit confirmation. No node identities, keys, configuration or backups are included.
- Firmware previously verified on compatible G3 nodes; the reusable wrapper has passed offline guard checks only, not a new live-device qualification.

**RF caution:** 22 dBm is the chip-drive cap before the external PA, not actual RF output or EIRP. Upstream's lower cap helps prevent PA saturation. Use stock settings unless hardware suitability and regional RF limits are verified. Select an appropriate TX setting and antenna for your authorization and hardware.

## Downloads

- USB updater ZIP: extract and read READ-ME.txt before running Start-Updater.cmd.
- Raw application BIN: for inspection or qualified update workflows only; not a generic/full-flash image.
- SHA256SUMS.txt: verify both downloads.
- Source patch and build provenance are in the repository's updater directory.

The ZIP was repackaged to remove local identifiers and file paths from documentation and validation metadata. The firmware bytes are unchanged. The firmware is derived from GPL-3.0 Meshtastic source. See the pinned upstream commit, included patch, build manifest and upstream license. The custom package is experimental and private pending complete redistribution review.
