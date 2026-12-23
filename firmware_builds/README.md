# Firmware downloads

The [v3.0.0-rc.1 prerelease](https://github.com/amuthesan/ARKBOT/releases/tag/v3.0.0-rc.1) contains the default XIAO ESP32-C6 build and SHA-256 checksums.

- `firmware.bin` is the application image for the existing compatible OTA layout.
- `firmware.factory.bin` combines the bootloader, partition table and application for a full installation. It is not an OTA image.

This candidate has been compiled and tested in software. It has not been flashed or tested on a physical robot. Joystick output defaults to preview. The classic calibration controls can still energize servos.

Previous artifacts are preserved on [archive/v2.0.1](https://github.com/amuthesan/ARKBOT/tree/archive/v2.0.1/firmware_builds). Those builds may contain obsolete credentials.
