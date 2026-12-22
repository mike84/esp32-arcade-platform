"""Generate an independent ESP-IDF project from a port and pinned sources."""
import argparse
import json
import os
from pathlib import Path
import re
import runpy
import subprocess

HERE = Path(__file__).resolve().parent
LOCK = json.loads((HERE / "sources.json").read_text())
EXTRA = {"duke3d": [], "darkforces": ["df-src", "df-box"],
         "descent": ["quake-src", "desc-src"], "ignition": ["quake-src", "ign-src"],
         "konami": ["quake-src", "mame-src"]}


def checkout(name):
    dep = LOCK[name]
    path = Path(os.environ.get("ARCADE_SOURCES", "build")) / name
    if not (path / ".git").exists():
        if "ARCADE_SOURCES" in os.environ or (path.exists() and any(path.iterdir())):
            raise SystemExit(f"Expected a checkout at {path}")
        subprocess.run(["git", "init", "-q", path], check=True)
    cmd = ["git", "-C", path]
    if subprocess.run(cmd + ["rev-parse", "--verify", "--quiet", "HEAD"], capture_output=True).returncode:
        subprocess.run(cmd + ["fetch", "--depth=1", dep["url"], dep["commit"]], check=True)
        subprocess.run(cmd + ["checkout", "--detach", dep["commit"]], check=True)
    if subprocess.check_output(cmd + ["rev-parse", "HEAD"], text=True).strip() != dep["commit"]:
        raise SystemExit(f"Unexpected revision at {path}, see sources.json")
    if name == "desc-src":
        if "ARCADE_SOURCES" not in os.environ:
            subprocess.run(cmd + ["submodule", "update", "--init", "--depth=1"], check=True)
        if any(line[0] != " " for line in subprocess.check_output(cmd + ["submodule", "status"], text=True).splitlines()):
            raise SystemExit("Missing or mismatched Descent submodules")
    return path


def board(args):
    p = json.loads((HERE / "boards" / (args.board + ".json")).read_text())
    if args.pins:
        changes = json.loads(args.pins.read_text())
        unknown = changes.keys() - p.keys()
        if unknown or any(type(p[k]) is not type(v) for k, v in changes.items()):
            raise SystemExit(f"Invalid pin override, unknown keys {unknown}")
        p.update(changes)
    if p["codec"] != p["expander"] or len(p["buttons"]) != 11:
        raise SystemExit("Use ES8311 with MCP23017 or plain I2S with eleven GPIO keys")
    used = [p[k] for k in "dc backlight mosi sclk cs sd_clk sd_cmd sd_d0 bclk ws dout".split()]
    used += [p[k] for k in ("scl", "sda", "amp_enable", "mclk")] if p["codec"] else p["buttons"]
    if not p["codec"] and p["mclk"] != -1:
        used.append(p["mclk"])
    if len(set(used)) != len(used) or any(type(n) is not int or n not in (*range(22), *range(37, 49)) for n in used):
        raise SystemExit("Duplicate or unavailable GPIO for N16R8")
    if not 0 <= p["madctl"] <= 255 or not 0 < p["spi_hz"] <= 80000000 or not 32 <= p["pad_address"] <= 39:
        raise SystemExit("Invalid display or expander setting")
    return p


def write(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    if isinstance(data, str):
        data = data.encode()
    if not path.exists() or path.read_bytes() != data:
        path.write_bytes(data)


def panel(p):
    cmds = (HERE / "ili9341.inc").read_text()
    return "    CMD_SWRESET, CMD_DELAY, 150,\n" + cmds.replace(
        "ARCADE_MADCTL", hex(p["madctl"])).replace("ARCADE_INVERSION", "0x21" if p["invert"] else "0x20")


def build_board(port, p, duke, main):
    if port == "duke3d":
        prefix = '#include "board.h"\n#include "keyboard.h"\n#include "port/keyboard.h"\n#include "touch.h"\n'
    elif port == "darkforces":
        prefix = '#include "cab.h"\n#include "boards.h"\n'
    else:
        prefix = '#include "esp_board.h"\n#include "esp_touch.h"\n'
        prefix += '#define PIN_TFT_BACKLIGHT {backlight}\n#define PIN_I2C_SDA {sda}\n#define PIN_I2C_SCL {scl}\n'.format(**p)
    prefix += f'#define ARCADE_CODEC {int(p["codec"])}\n'
    prefix += '#define ARCADE_PAD {pad_address}\n#define ARCADE_AMP {amp_enable}\n'.format(**p)
    prefix += '#define ARCADE_BUTTONS {' + ','.join(map(str, p["buttons"])) + '}\n'
    codec = (duke / "board_l2.c").read_text().split("void boardAudioCodecInit(void)")[1]
    regs = codec.split("static const uint8_t init[][2] =")[1].split("};")[0]
    driver = (HERE / "board.inc").read_text().replace("/*REGISTERS*/", regs + "};")
    custom = port in ("duke3d", "darkforces")
    pad = Path("pad.inc") if custom else HERE / "controls.inc"
    write(main / ("board.c" if custom else "cabinet.c"), prefix + driver + pad.read_text())
    hdr = '''#pragma once
#include <stdint.h>
#include <stddef.h>
#include "driver/gpio.h"
#ifdef __cplusplus
extern "C"
#endif
void arcadeScale(int16_t *data, size_t bytes);
'''
    for key in ("sd_clk", "sd_cmd", "sd_d0", "mclk", "bclk", "ws", "dout"):
        hdr += f'#define ARCADE_{key.removeprefix("sd_").upper()} ((gpio_num_t){p[key]})\n'
    write(main / "arcade_hw.h", hdr)


def duke_display(p, src, dest):
    pins = dict(BOARD_NAME='"Arcade S3"', DISPLAY_CONTROLLER="DISPLAY_CONTROLLER_ST7789",
                DISPLAY_SPI_HOST="SPI2_HOST", DISPLAY_SPI_CLOCK_HZ=p["spi_hz"],
                DISPLAY_MADCTL=hex(p["madctl"]), DISPLAY_INVERT_COLORS=int(p["invert"]),
                PIN_SPI_MOSI=p["mosi"], PIN_SPI_MISO=-1, PIN_SPI_SCK=p["sclk"],
                PIN_TFT_CS=p["cs"], PIN_TFT_DC=p["dc"], PIN_TFT_BACKLIGHT=p["backlight"],
                SD_MODE="SD_MODE_SDMMC_1BIT", PIN_SD_CLK=p["sd_clk"], PIN_SD_CMD=p["sd_cmd"],
                PIN_SD_D0=p["sd_d0"], PIN_I2C_SDA=p["sda"], PIN_I2C_SCL=p["scl"],
                PIN_I2S_MCLK=p["mclk"], PIN_I2S_BCK=p["bclk"], PIN_I2S_WS=p["ws"],
                PIN_I2S_DOUT=p["dout"], AUDIO_OUTPUT_SHIFT=8, AUDIO_HAS_CODEC=int(p["codec"]))
    h = (src / "port/boards.h").read_text().split("#if BOARD ==")[0]
    write(dest / "port/boards.h", h + "".join(f"#define {k} {v}\n" for k, v in pins.items()) + "#endif\n")
    s = (src / "display.c").read_text().replace("ST7789 SPI", "ILI9341 SPI")
    a = s.index("    CMD_SWRESET, CMD_DELAY, 150,")
    write(dest / "display.c", s[:a] + panel(p) + s[s.index("    CMD_END", a):])
    for name in ["display_frame.h", "font8x8.c", "port/font8x8.h"]:
        write(dest / name, (src / name).read_bytes())


def quake_display(p, src, dest, engine):
    for name in ["esp_board.h", "esp_touch.h", "font8x8.h", "font8x8.c", "port/display.h"]:
        write(dest / Path(name).name, (src / name).read_bytes())
    s = (src / "board_config.h").read_text()
    a = s.index("// Generic board:")
    cfg = dict(DISPLAY_CONTROLLER="DISPLAY_CONTROLLER_ILI9341", DISPLAY_SPI_CLOCK_HZ=p["spi_hz"],
               DISPLAY_PIN_MOSI=p["mosi"], DISPLAY_PIN_SCLK=p["sclk"], DISPLAY_PIN_CS=p["cs"],
               DISPLAY_PIN_DC=p["dc"], DISPLAY_MADCTL=hex(p["madctl"]), SD_MODE="SD_MODE_SDMMC_1BIT",
               SD_PIN_MOSI=p["sd_cmd"], SD_PIN_MISO=p["sd_d0"], SD_PIN_SCLK=p["sd_clk"],
               AUDIO_OUTPUT="AUDIO_OUTPUT_ES8311", AUDIO_PIN_MCLK=p["mclk"], AUDIO_PIN_BCLK=p["bclk"],
               AUDIO_PIN_WS=p["ws"], AUDIO_PIN_DOUT=p["dout"], BLE_HID_ENABLED=0,
               TOUCH_CONTROLS_ENABLED=0, DISPLAY_STRETCH_TO_FULL_HEIGHT=0)
    for key, value in cfg.items():
        r, n = re.subn(r"(?m)^#define " + key + r"\s+.*$", f"#define {key} {value}", s[a:])
        assert n == 1, key
        s = s[:a] + r
    write(dest / "board_config.h", s)
    s = (src / "esp_display.c").read_text()
    a = s.index("static const uint8_t initCommands[]", s.index("#elif DISPLAY_CONTROLLER == DISPLAY_CONTROLLER_ILI9341"))
    write(dest / "esp_display.c", s[:a] + "static const uint8_t initCommands[] = {\n" + panel(p)
          + "    CMD_DISPON, CMD_DELAY, 10,\n" + s[s.index("    CMD_END", a):])
    cm = (HERE / "main.cmake").read_text().replace("@ENGINE@", engine)
    write(dest / "CMakeLists.txt", cm.replace("@OPT@", "" if engine == "dxx" else "-O3"))


def prepare(port):
    if not __debug__:
        raise SystemExit("Run without Python -O so staging checks are enabled")
    parser = argparse.ArgumentParser()
    parser.add_argument("--board", choices=["freenove", "generic"], required=True)
    parser.add_argument("--pins", type=Path)
    if port == "konami":
        parser.add_argument("--game", choices=["tmnt", "simpsons", "asterix"], required=True)
        parser.add_argument("--rom-dir", type=Path, required=True)
    args = parser.parse_args()
    p = board(args)
    sources = {n: checkout(n) for n in ["duke3d-src", *EXTRA[port]]}
    app = Path("build") / getattr(args, "game", "app")
    duke = sources["duke3d-src"] / "Duke3D-ESP32S3/main"
    d3 = Path("build/support") if port == "darkforces" else app
    write(app / "partitions.csv", (HERE / "partitions.csv").read_bytes())
    if port in ("duke3d", "darkforces"):
        write(d3 / "sdkconfig.defaults", (HERE / "dn3d.defaults").read_bytes())
        duke_display(p, duke, d3 / "main")
    else:
        write(app / "sdkconfig.defaults", (HERE / "desc.defaults").read_bytes())
        quake_display(p, sources["quake-src"] / "QuakeESP32S3/main", app / "main",
                      {"descent": "dxx", "ignition": "ign", "konami": "konami"}[port])
    build_board(port, p, duke, app / "main")
    runpy.run_path("stage.py", init_globals=dict(sources=sources, app=app, d3=d3, args=args))
    print(f"Prepared {app} for {args.board}. Run idf.py -C {app} build")
