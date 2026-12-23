# Building the firmware

The [v3.0.0-rc.1 prerelease](https://github.com/amuthesan/ARKBOT/releases/tag/v3.0.0-rc.1) is source-only. From the repository root, use PlatformIO to build the default XIAO ESP32-C6 firmware.

```sh
pio run -e seeed_xiao_esp32c6
```

The build outputs are in `.pio/build/seeed_xiao_esp32c6/`.

- `firmware.bin` is the application image for the existing compatible OTA layout.
- `firmware.factory.bin` combines the bootloader, partition table and application for a full installation. It is not an OTA image.

Keep local settings and compiled images private. The default build starts with PWM released. Joystick drive defaults to preview. Classic calibration and control routes can energize servos. The release candidate has been built and tested in software only.

Previous artifacts are preserved on [archive/v2.0.1](https://github.com/amuthesan/ARKBOT/tree/archive/v2.0.1/firmware_builds). Those builds may contain obsolete credentials.
