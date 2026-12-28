#!/usr/bin/env bash
# Prepare a pinned Klipper checkout and M1 config examples without installing.
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd -P)
if [[ $# != 2 || ${1:-} == --help ]]; then
  echo "Usage: bash scripts/prepare-klipper.sh /path/to/clean/klipper /path/to/new/config-directory"
  echo 'Klipper must be at v0.14.0.'
  echo 'Prepares a patched checkout and example configs; never changes services.'
  [[ ${1:-} == --help ]] && exit 0 || exit 2
fi
k=$(cd "$1" && pwd -P)
out=$(realpath -m "$2")
[[ ! -e "$out" ]] || { echo "Config destination already exists: $out" >&2; exit 1; }
[[ -d "$(dirname "$out")" ]] || { echo 'Config destination parent does not exist.' >&2; exit 1; }
if command -v systemctl >/dev/null && systemctl list-unit-files 'klipper*.service' --no-legend 2>/dev/null | grep -q .; then
  echo 'Warning: an existing Klipper service was found; it will not be changed.' >&2
  active_dir=$(systemctl show -p WorkingDirectory --value klipper.service 2>/dev/null || true)
  [[ "$active_dir" != "$k" ]] || { echo 'Refusing to patch the installed Klipper checkout.' >&2; exit 1; }
fi
bash "$repo/scripts/patch-klipper.sh" "$k"
mkdir -p "$out/macros" "$out/panel"
cp "$repo/printer.cfg.sample" "$out/printer-base.cfg"
cp "$repo/printer-headless.cfg.sample" "$out/printer-headless.cfg"
cp "$repo/printer-lcd.cfg.sample" "$out/printer-lcd.cfg"
cp "$repo/macros/m1_startup_macros.cfg" "$out/macros/"
cp "$repo/panel/controls.cfg" "$repo/panel/display.cfg" "$out/panel/"
printf 'Prepared config examples in %s. Choose one as printer.cfg and edit printer-base.cfg.\n' "$out"
printf 'No service was installed, restarted, or modified.\n'
