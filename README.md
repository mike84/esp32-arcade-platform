# ESP32-S3 arcade board support

Hardware profiles and project generator for standalone ESP-IDF games. Start with one of the ports below. Its `prepare.py` fetches a pinned revision of this repository and generates a single-game project. No launcher, over-the-air slot or game data is bundled here.

| Port | Local data |
| --- | --- |
| [Duke Nukem 3D](https://github.com/mike84/esp32-duke3d) | Registered DOS 1.3D GRP |
| [Dark Forces](https://github.com/mike84/esp32-darkforces) | DOS GOB and LFD files |
| [Descent](https://github.com/mike84/esp32-descent) | Descent 1 HOG and PIG |
| [Ignition](https://github.com/mike84/esp32-ignition) | DOS installation and optional CD audio |
| [Konami arcade](https://github.com/mike84/esp32-konami-arcade) | One supported TMNT, Simpsons or Asterix set |

## Hardware

Use a dual-core ESP32-S3 N16R8 with 16 MiB QIO flash, 8 MiB octal PSRAM and a 320 × 240 landscape ILI9341. The CPU runs at 240 MHz. Both profiles use native **one-bit SDMMC** and FAT32. SPI-only SD breakouts that share the LCD bus need a different storage driver. Use a common ground and 3.3 V logic. Check your module schematic before connecting anything.

| Signal | [Freenove FNK0104](boards/freenove.json) | [Generic](boards/generic.json) |
| --- | --- | --- |
| LCD MOSI, clock, CS | 11, 12, 10 | 11, 12, 10 |
| LCD D/C, backlight enable (active high) | 46, 45 | 13, 21 |
| microSD CLK, CMD, DAT0 | 38, 40, 39 | 38, 40, 39 |
| I²S BCLK, LRCLK, data out | 5, 7, 8 | 5, 7, 8 |
| Audio | ES8311 at 0x18, MCLK 4, amp mute 1 | Standard I²S amp, e.g. MAX98357A, no MCLK |
| I²C SDA, SCL | 16, 15 | Unused |

For a generic build, wire the LCD for write-only SPI and provide a hardware reset at power-up, e.g. connect LCD reset to the board reset signal if compatible. The driver issues a software reset. Use a suitable backlight driver with a logic enable input. Check the card socket for [Espressif's required SD pull-ups](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-reference/peripherals/sd_pullup_requirements.html), including unused data lines. Connect speaker leads to the amplifier's speaker outputs.

## Controls

Connect each normally open switch between its input and ground. The firmware enables pull-ups. The Freenove profile expects a separate MCP23017 expander at 0x20, powered at 3.3 V. The generic profile uses direct GPIO. Reset below is a game button. Keep it separate from EN.

| Switch | MCP23017 | Generic GPIO |
| --- | --- | --- |
| Reset | A0 | 42 |
| Down | A1 | 2 |
| Volume | A2 | 14 |
| Up | A3 | 1 |
| Left | A4 | 16 |
| Right | A5 | 17 |
| Start | A6 | 18 |
| B | A7 | 9 |
| A | B0 | 4 |
| L | B1 | 15 |
| R | B2 | 47 |

Volume cycles through mute and three levels, starting low. The codec profile adjusts hardware gain. Generic builds scale PCM in software. Hold Reset alone for three seconds to reboot the game.

## Adapting another S3

In the game's root create a local file such as `my-pins.json`. Supply only overrides or copy the whole profile. GPIO numbers are decimal. The order of the eleven `buttons` entries follows the table above.

```json
{"backlight": 41, "spi_hz": 20000000, "madctl": 104, "invert": true}
```

Run `python -X utf8 prepare.py --board generic --pins my-pins.json` with any extra game arguments, then repeat the port's build commands. Pin validation catches duplicates, but cannot detect pins reserved by your particular board. Use `madctl` 168 or 104 for opposite landscape orientations. Try `invert` for negative colours. Keep the SD and LCD wiring short. Touch, RGB panels, quad-SPI displays and Bluetooth controls require additional drivers.

## How staging works

[arcade.py](arcade.py) fetches the selected [upstream revisions](sources.json), generates the panel and input drivers, and runs the game's staging script. Generating a project needs Python 3.11 and Git. Build it with ESP-IDF 5.3.5 and the toolchain specified by the game. A custom `ARCADE_PLATFORM` path selects an explicitly trusted local copy for development. `ARCADE_SOURCES` can point at a directory of existing, clean source checkouts named after the lock keys. Leave both unset for normal use.

The generated [partition table](partitions.csv) has a single 3 MiB factory app at 0x10000. Flashing a game replaces the bootloader, partition table and app. Back up existing firmware and saves first. Never flash this layout onto a multigame installation you intend to keep.

For a staging check, run `python -m unittest test_profiles` here. The tests exercise both profiles, invalid pin assignments and display command generation without downloading dependencies.

See [upstream credits](NOTICE.md) before redistributing any combined work.
