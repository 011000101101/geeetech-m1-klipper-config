# Geeetech M1 Klipper setup, SD flashing, and SWD recovery

This procedure is tested on one Geeetech M1 mainboard marked with an
STM32F103/APM32E103 VET6-class MCU and an `8.000` MHz crystal. Confirm that your
board matches before proceeding. The configuration is experimental and the
stock LCD is disabled by default. See the [front panel driver](../panel/README.md)
before considering an experimental TFT build.

## 1. Review backup and recovery

SD installation uses the manufacturer's intended firmware update path and does not require an SWD probe. A correctly built and padded application-only image is written to the application region and is intended to leave the bootloader unchanged. The update still carries some risk, including an incorrect image or interruption during flashing.

A verified full 512 KiB flash backup and a working SWD recovery probe provide a way to restore the bootloader and application if needed. A backup does not prevent damage or guarantee recovery if the hardware or probe fails. A vendor `GTM32Source.bin` starts at offset `0x7000`; it is not a full backup of the bootloader and board state.

If you have a probe, make the backup as follows:

The labeled 2x3 mainboard header has these signals:

| Board label | SWD probe signal |
| --- | --- |
| `DIO` | `SWDIO` |
| `CLK` | `SWCLK` |
| `RST` | `NRST` |
| `GND` | `GND` |
| `3.3V` | `VTref` only |

Use the labels, not an assumed connector pin order. Power the mainboard from the
printer normally. Connect `3.3V` only as the probe's target-voltage reference;
do not use the probe to power the printer. Keep clear of mains and 24 V wiring.

The commands below use a CMSIS-DAP probe and OpenOCD. Substitute the correct
interface configuration if using an ST-Link or another supported probe.

```sh
openocd \
  -f interface/cmsis-dap.cfg \
  -f target/stm32f1x.cfg \
  -c "adapter speed 1000" \
  -c "init; reset halt; dump_image geeetech-m1-stock-full.bin 0x08000000 0x80000; shutdown"

sha256sum geeetech-m1-stock-full.bin
```

Make a second readout and compare it byte-for-byte before trusting the backup:

```sh
openocd \
  -f interface/cmsis-dap.cfg \
  -f target/stm32f1x.cfg \
  -c "adapter speed 1000" \
  -c "init; reset halt; dump_image geeetech-m1-stock-full.verify.bin 0x08000000 0x80000; shutdown"

cmp geeetech-m1-stock-full.bin geeetech-m1-stock-full.verify.bin
```

Keep the first dump, its SHA-256, and a copy on another device. Do not continue
unless `cmp` succeeds and both files are exactly 524288 bytes.

## 2. Build Klipper for the stock bootloader and USB-UART bridge

Use a clean checkout of Klipper at `v0.14.0` and an existing empty output directory. For example, create a checkout with `git clone https://github.com/Klipper3d/klipper.git ~/m1-klipper` and `git -C ~/m1-klipper checkout --detach v0.14.0`. With the ARM GCC toolchain installed, from this project run:

```sh
bash scripts/build-firmware.sh headless /path/to/clean/klipper /path/to/empty/output
```

For the experimental LCD variant use `lcd` and follow [LCD installation](../panel/README.md) to install its matching host. The helper builds STM32F103 firmware for a 28 KiB bootloader offset, 8 MHz crystal and USART1 at 250000 baud. It packages the result and records build details without flashing or restarting anything. It requires a fresh checkout with no existing `.config` or `out/` directory.

## 3. Install the firmware from SD

The stock bootloader installed both headless and LCD Klipper images on one M1. Correctly packaged application-only images are intended to preserve the bootloader; results may differ on other boards.

The build helper creates `GTM32Source.bin` in the output directory. For an existing compatible Klipper binary, `python3 scripts/package_sd_update.py /path/to/klipper/out/klipper.bin --output-directory DIRECTORY` performs only the packaging; ensure the firmware was built with the settings above.

Copy `GTM32Source.bin` to the root of an SD card recognized by the printer,
insert it, and restart the printer. Allow the update to finish without
interrupting power. The file remained on the card after installation. Remove the file or card after the update before restarting again; repeated flashing has not been ruled out.

If the update does not start or Klipper does not connect afterward, check the board and build settings and use the SWD procedure below if needed. Do not experiment with differently wrapped images: the
recovered vendor format is a raw application binary.

The packager pads the raw application image to a four-byte boundary and checks the bootloader's size limit. Do not prepend the bootloader offset or add a header. Byte zero of `GTM32Source.bin` is byte zero of Klipper's `out/klipper.bin`.

## 4. Alternative: flash only the application region over SWD

Stop the Klipper service on the host if it is already running. With the target
powered and the SWD probe connected, flash the raw binary at the application
address:

```sh
openocd \
  -f interface/cmsis-dap.cfg \
  -f target/stm32f1x.cfg \
  -c "adapter speed 1000" \
  -c "init; reset halt; flash write_image erase out/klipper.bin 0x08007000 bin; verify_image out/klipper.bin 0x08007000 bin; reset run; shutdown"
```

Run this from the Klipper checkout, or replace `out/klipper.bin` with its full
path. Do not issue a mass-erase command: the lower `0x7000` bytes contain the
stock bootloader that this workflow intentionally preserves.

## 5. Install and personalize the configuration

Copy both the sample and macro directory into the Klipper configuration
directory, then rename the sample:

```sh
cp printer.cfg.sample ~/printer_data/config/printer-base.cfg
cp printer-headless.cfg.sample ~/printer_data/config/printer.cfg
cp -r macros ~/printer_data/config/
mkdir -p ~/printer_data/config/panel
cp panel/controls.cfg panel/display.cfg ~/printer_data/config/panel/
```

For the LCD variant use `printer-lcd.cfg.sample` instead and follow [LCD installation](../panel/README.md). Edit `printer-base.cfg` and replace both placeholders:

- Find the CH340 path with `ls /dev/serial/by-id/` and set `[mcu] serial`.
- Set `[virtual_sdcard] path` to the host's actual G-code directory. This is a directory on the host, not the physical printer SD slot.

The sample deliberately contains no saved bed mesh or machine-specific probe
offset. On first connection, verify every input and output before moving or
heating:

1. Confirm temperatures are plausible at room temperature.
2. Run `QUERY_ENDSTOPS` and manually actuate each endstop.
3. Test each axis at low speed and be ready to cut power.
4. Verify heater temperature rises on the matching sensor and stop immediately
   if it does not.
5. Verify the load-cell probe triggers reliably, then run `PROBE_CALIBRATE` and
   `SAVE_CONFIG`.
6. Run the normal Klipper PID and motion calibrations for your own machine.
7. Test the wipe and purge locations cautiously before starting a print.

The sample uses physical endstops and configures the X/Y TMC2209 drivers over the recovered shared UART bus. The Klipper UART mapping and the assumed current-sense resistor have not been verified on the printer. Check communication, current and measured travel on both axes before normal operation.

The supplied `START_PRINT` performs a hot wipe, cool load-cell mesh, reheat,
and purge. The wipe height is the recovered vendor value of 0.5 mm; the default
stroke count is reduced from 12 to 6. The purge speed is reduced from 6.5 to
3 mm/s to avoid Klipper's maximum volumetric extrusion limit.

## 6. Roll back to the captured stock image

Use only your own verified full-flash dump. With the printer halted and attached
over SWD:

```sh
openocd \
  -f interface/cmsis-dap.cfg \
  -f target/stm32f1x.cfg \
  -c "adapter speed 1000" \
  -c "init; reset halt; flash write_image erase geeetech-m1-stock-full.bin 0x08000000 bin; verify_image geeetech-m1-stock-full.bin 0x08000000 bin; reset run; shutdown"
```

Verify the backup's recorded SHA-256 again before restoring it. A vendor
`GTM32Source.bin` alone is not a substitute for this full image.
