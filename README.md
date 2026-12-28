# Geeetech M1 Klipper configuration

Development configuration for the Geeetech M1. X/Y TMC UART settings are experimental and have not yet been validated on the printer. Hardware revisions may differ. Motion, heaters, probing and printing have been exercised; calibrate and verify your own machine before printing.

Two configurations are provided. Both support the knob's RGB LEDs. The headless configuration uses stock Klipper. The optional LCD configuration requires the included experimental display driver and a matching patched Klipper host and MCU firmware. The display driver has displayed the status and menu on one printer.

## Setup

1. Review [backup, recovery and SD firmware installation](docs/setup.md). SD installation uses the manufacturer’s intended update path and needs no SWD probe. A verified full-flash backup and recovery probe provide an additional recovery option.
2. Choose a host setup path:
   - **Prepare only:** obtain a clean Klipper checkout at `v0.14.0` and run `bash scripts/prepare-klipper.sh /path/to/klipper /path/to/new/config-directory`. This applies the LCD patch and prepares both configs without installing or changing services. See [host setup](panel/README.md) for the exact commands.
   - **Fresh KIAUH setup (experimental):** on a Linux host with no existing Klipper installation, connect the printer and run `bash scripts/setup-with-kiauh.sh lcd "$HOME/klipper" /dev/serial/by-id/YOUR-DEVICE`. It prepares the patched source, installs a pinned KIAUH checkout, and launches KIAUH. **Answer no when KIAUH asks to overwrite the existing Klipper checkout**, and no to an example printer config. This integration is not yet tested end to end; see [host setup](panel/README.md) first.
3. Build and install matching MCU firmware using the tested M1 SD bootloader. The previously tested development-revision image does not match v0.14.0; rebuild and flash a matching MCU image when migrating. Remove `GTM32Source.bin` from the SD card afterward.
4. Check the Klipper service and run configuration checks; calibrate the probe, heaters, motion and print macros before printing. Values in the sample are starting points, not portable calibration results.

The `[virtual_sdcard]` path is a **host directory** for G-code. The printer's physical SD slot is used by the stock bootloader for firmware updates; the supplied Klipper config does not print from that slot. Upload prints to the host through your web interface or copy them to the host G-code directory.

The macros set the knob LED green during `START_PRINT`, yellow on `PAUSE`, green on `RESUME`, and off on `END_PRINT` or `CANCEL_PRINT`. A controlled virtual-SD print error turns it red and turns off heaters. This is a convenience indicator, not a fault alarm: a shutdown or communication failure can leave it off or stale. Check Klipper for errors. Prints must call the supplied start and end macros for those transitions.

## Optional LCD

The display and encoder require the patched host and MCU firmware. The driver checks the data bus and display ID before activating the LCD; the observed panel had an intermittent D4/D5 fault. See [LCD installation](panel/README.md) for building, installing, and update precautions. Keep the display disabled if the bus check fails.

## License

The configuration, scripts and documentation are MIT licensed; see [LICENSE](LICENSE). The Klipper display integration patch and display driver sources are GPL-3.0-only; see [panel/COPYING.GPL-3.0](panel/COPYING.GPL-3.0). Klipper is a separate GPL-licensed project; its copyright and license notices apply. The display initialization sequences were recovered from the printer's stock firmware.
