#!/usr/bin/env bash
# Fresh single-instance setup. KIAUH handles dependencies and service creation.
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd -P)
klipper_revision=c9559fa04ec6b11fb1a9a1610903546319fcf310
kiauh_revision=8f5b21280c1e6be6963a7add63484a35c49d8d94
fail() { echo "Error: $*" >&2; exit 1; }
if [[ $# != 3 || ( $1 != lcd && $1 != headless ) ]]; then
  echo "Usage: bash scripts/setup-with-kiauh.sh lcd|headless \$HOME/klipper /dev/serial/by-id/DEVICE" >&2
  exit 2
fi
variant=$1
k=$(realpath -m "$2")
serial=$3
data="$HOME/printer_data"
config="$data/config"
prepared="$HOME/m1-prepared-config"
kiauh="$HOME/kiauh"
[[ $EUID != 0 ]] || fail 'Run as the printer user, not root.'
[[ "$k" == "$(realpath -m "$HOME/klipper")" ]] || fail 'This KIAUH version installs Klipper only at ~/klipper.'
for path in "$k" "$HOME/klippy-env" "$prepared"; do
  [[ ! -e "$path" ]] || fail "Already exists: $path. This is a fresh-install helper."
done
# A glob with no matches can make systemctl exit 1. List all units and filter
# instead, so an empty result is distinct from a failed systemd query.
unit_filter='$1 ~ /^klipper([-_@][^[:space:]]*)?\.service$/ { print $1 }'
units=$(systemctl list-unit-files --no-legend --no-pager | awk "$unit_filter") || fail 'Cannot query systemd unit files; see the error above.'
[[ -z "$units" ]] || fail "A Klipper service already exists: $units"
units=$(systemctl list-units --all --plain --no-legend --no-pager | awk "$unit_filter") || fail 'Cannot query loaded systemd services; see the error above.'
[[ -z "$units" ]] || fail 'A Klipper service is already loaded.'
[[ "$serial" == /dev/serial/by-id/* && -c "$serial" ]] || fail 'Pass the connected printer device under /dev/serial/by-id/.'
for f in printer.cfg printer-base.cfg macros/m1_startup_macros.cfg panel/controls.cfg panel/display.cfg; do
  [[ ! -e "$config/$f" ]] || fail "Configuration already exists: $config/$f"
done
command -v git >/dev/null || fail 'Install git first.'
if [[ -e "$kiauh" ]]; then
  [[ -x "$kiauh/kiauh.sh" && $(git -C "$kiauh" rev-parse HEAD 2>/dev/null) == "$kiauh_revision" ]] || fail 'Existing ~/kiauh is not the supported pinned version; it was not changed.'
  [[ -z $(git -C "$kiauh" status --porcelain --untracked-files=normal) ]] || fail 'Existing ~/kiauh has uncommitted changes.'
fi
printf 'Preparing pinned Klipper and KIAUH source checkouts...\n'
git clone --no-checkout https://github.com/Klipper3d/klipper.git "$k"
git -C "$k" checkout --detach v0.14.0
[[ $(git -C "$k" rev-parse HEAD) == "$klipper_revision" ]] || fail 'Unexpected v0.14.0 tag commit.'
bash "$repo/scripts/prepare-klipper.sh" "$k" "$prepared"
if [[ ! -e "$kiauh" ]]; then
  git clone --no-checkout https://github.com/dw-0/kiauh.git "$kiauh"
  git -C "$kiauh" checkout --detach "$kiauh_revision"
fi
cat <<'HELP'
KIAUH will now open. Install ONE Klipper instance, plus Moonraker and a web UI
if desired. When asked whether to overwrite ~/klipper, answer NO: it is the
already patched checkout. When asked to create an example printer.cfg, answer
NO. Exit KIAUH when finished. Do not update Klipper through KIAUH or Moonraker
unless an updated M1 patch and matching MCU firmware are available.
HELP
"$kiauh/kiauh.sh"
[[ -x "$HOME/klippy-env/bin/python" ]] || fail 'KIAUH did not install its Klipper Python environment.'
[[ $(git -C "$k" rev-parse HEAD) == "$klipper_revision" ]] || fail 'KIAUH changed the pinned Klipper revision.'
for f in src/stm32/m1_tft.c klippy/extras/display/m1_tft.py klippy/extras/display/m1_init.py; do
  [[ -f "$k/$f" ]] || fail "The patched file is missing: $k/$f. Did KIAUH overwrite the checkout?"
done
cmp -s "$repo/panel/m1_tft.c" "$k/src/stm32/m1_tft.c" || fail 'The MCU driver differs.'
cmp -s "$repo/panel/m1_tft.py" "$k/klippy/extras/display/m1_tft.py" || fail 'The host driver differs.'
cmp -s "$repo/panel/m1_init.py" "$k/klippy/extras/display/m1_init.py" || fail 'The display initialization differs.'
git -C "$k" apply --reverse --check "$repo/panel/klipper.patch" || fail 'The integration patch is missing.'
[[ $(systemctl show -p WorkingDirectory --value klipper.service) == "$k" ]] || fail 'KIAUH service does not use the prepared checkout.'
[[ -r "$data/systemd/klipper.env" ]] && grep -Fq "$k/klippy/klippy.py" "$data/systemd/klipper.env" || fail 'Could not verify the KIAUH service source.'
for f in printer.cfg printer-base.cfg macros/m1_startup_macros.cfg panel/controls.cfg panel/display.cfg; do
  [[ ! -e "$config/$f" ]] || fail "Configuration exists: $config/$f; no file was overwritten."
done
sudo systemctl stop klipper.service
mkdir -p "$config/macros" "$config/panel" "$data/gcodes"
python3 - "$prepared/printer-base.cfg" "$config/printer-base.cfg" "$serial" "$data/gcodes" <<'PYCONFIG'
from pathlib import Path
import sys
sample, target, serial, gcodes = sys.argv[1:]
text = Path(sample).read_text().replace('/dev/serial/by-id/<your-ch340-device-id>', serial).replace('/home/<your-user>/printer_data/gcodes', gcodes)
if '<your-' in text:
    raise SystemExit('Unresolved configuration placeholder')
with open(target, 'x') as out:
    out.write(text)
PYCONFIG
set -C
cat "$prepared/macros/m1_startup_macros.cfg" > "$config/macros/m1_startup_macros.cfg"
cat "$prepared/panel/controls.cfg" > "$config/panel/controls.cfg"
if [[ "$variant" == lcd ]]; then cat "$prepared/panel/display.cfg" > "$config/panel/display.cfg"; fi
cat "$prepared/printer-$variant.cfg" > "$config/printer.cfg"
sudo systemctl start klipper.service
printf '\nM1 config installed. Inspect: systemctl status klipper --no-pager\n'
printf 'Klipper log: %s/logs/klippy.log\n' "$data"
printf 'Verify temperatures, endstops and calibration before moving or heating.\n'
