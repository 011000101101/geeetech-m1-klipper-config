#!/usr/bin/env bash
# Apply the M1 display integration to a clean, pinned Klipper checkout.
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd -P)
revision=c9559fa04ec6b11fb1a9a1610903546319fcf310
[[ $# == 1 ]] || { echo "Usage: $0 /path/to/clean/klipper" >&2; exit 2; }
k=$(cd "$1" && pwd -P)
[[ $(git -C "$k" rev-parse HEAD) == "$revision" ]] || { echo "Klipper must be at v0.14.0 ($revision)" >&2; exit 1; }
[[ -z $(git -C "$k" status --porcelain --untracked-files=normal) ]] || { echo 'Klipper checkout must be clean.' >&2; exit 1; }
for f in src/stm32/m1_tft.c klippy/extras/display/m1_tft.py klippy/extras/display/m1_init.py; do
  [[ ! -e "$k/$f" ]] || { echo "Already exists: $k/$f" >&2; exit 1; }
done
git -C "$k" apply --check "$repo/panel/klipper.patch"
git -C "$k" apply "$repo/panel/klipper.patch"
cp "$repo/panel/m1_tft.c" "$k/src/stm32/"
cp "$repo/panel/m1_tft.py" "$repo/panel/m1_init.py" "$k/klippy/extras/display/"
echo "Patched Klipper at $k. No service was restarted or firmware flashed."
