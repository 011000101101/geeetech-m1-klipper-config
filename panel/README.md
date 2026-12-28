# Optional M1 LCD

The M1 LCD uses a 16-bit parallel bus. This experimental driver supports detected GC9306 and GC9307 controllers, and uses the stock knob encoder and button. The driver has displayed the status and menu on one physical printer.

The knob LEDs work independently with stock Klipper via `controls.cfg` and are included in both sample configurations.

## Host setup: prepare only

Use a clean checkout at the exact revision used by the installed MCU firmware. From this repository on the host:

```sh
git clone https://github.com/Klipper3d/klipper.git ~/m1-klipper-source
git -C ~/m1-klipper-source checkout --detach v0.14.0
bash scripts/prepare-klipper.sh ~/m1-klipper-source ~/m1-prepared-config
```

This patches the checkout and prepares `printer-base.cfg`, `printer-lcd.cfg`, `printer-headless.cfg`, `macros/` and `panel/` in the new config directory. It does not install dependencies, create or restart a service, or flash firmware. It warns if a Klipper service exists and refuses to patch its configured working directory. To use the LCD, install and run Klipper's host from this patched source with its matching dependencies and a service, and copy the prepared configs to that service's config directory. Rename `printer-lcd.cfg` to `printer.cfg`; edit the serial and G-code directory placeholders in `printer-base.cfg`. Do not overwrite another printer's configuration.

For a fresh single-instance host, the optional experimental KIAUH path is:

```sh
ls /dev/serial/by-id/
bash scripts/setup-with-kiauh.sh lcd "$HOME/klipper" /dev/serial/by-id/YOUR-DEVICE
```

It refuses existing Klipper services, source, environment and conflicting configuration, then prepares the pinned patched checkout at `~/klipper` and bootstraps a pinned KIAUH checkout at `~/kiauh` (or reuses the same clean pinned version). KIAUH creates the environment and service. In KIAUH select one Klipper instance, answer **no** to overwriting `~/klipper`, and answer **no** to creating an example printer.cfg. Install Moonraker and a web UI in KIAUH if desired, then exit KIAUH. The helper verifies the patch and service, installs the M1 config, and starts Klipper. It does not flash firmware. If interrupted or a check fails, inspect the reported files and service before retrying; it will not overwrite a partial installation. This orchestration is not yet tested end to end on a fresh machine.

Check `systemctl status klipper --no-pager` and `~/printer_data/logs/klippy.log` for `M1 TFT detected`. Both host and MCU must use the matching revision. Automatic Klipper updates can remove or conflict with the patch; update the host and MCU together only after testing a compatible patch. If the screen stays dark, disable its include and check the log.

For an MCU build, use a separate clean checkout with `bash scripts/build-firmware.sh lcd /path/to/clean/klipper /path/to/empty/output`. It builds STM32F103 firmware for a 28 KiB bootloader offset, 8 MHz crystal and USART1 at 250000 baud. Follow [setup and recovery](../docs/setup.md) for SD installation and first-use checks.

The display's bus preflight rejects faults and unknown IDs. An intermittent short between D4 and D5 was observed on the test printer. If the driver reports a bus fault, disable the display and inspect the hardware with power disconnected; do not bypass the guard.

Klipper updates can replace or conflict with the patch. To update, build and test a compatible patch and both host and MCU together; until then retain the pinned checkout and working firmware. The files `m1_tft.c`, `m1_tft.py`, `m1_init.py` and `klipper.patch` are GPL-3.0-only. The initialization sequences were recovered from the printer's stock firmware. The host driver uses Klipper's display framework; Klipper's copyright and license notices apply.
