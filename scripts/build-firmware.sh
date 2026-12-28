#!/usr/bin/env bash
# Build and package one M1 variant from a clean Klipper checkout.
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd -P)
[[ $# == 3 ]] || { echo "Usage: $0 headless|lcd /path/to/clean/klipper /path/to/existing/output-dir" >&2; exit 2; }
variant=$1
k=$(cd "$2" && pwd -P)
out=$(cd "$3" && pwd -P)
revision=c9559fa04ec6b11fb1a9a1610903546319fcf310
[[ "$variant" == headless || "$variant" == lcd ]] || { echo 'Invalid variant' >&2; exit 2; }
[[ $(git -C "$k" rev-parse HEAD) == "$revision" && -z $(git -C "$k" status --porcelain --untracked-files=normal) ]] || { echo 'A clean pinned Klipper checkout is required.' >&2; exit 1; }
[[ ! -e "$k/.config" && ! -e "$k/out" ]] || { echo "Existing .config or out directory; use a fresh checkout." >&2; exit 1; }
[[ ! -e "$out/GTM32Source.bin" && ! -e "$out/build-info.txt" ]] || { echo 'Output already exists.' >&2; exit 1; }
if [[ "$variant" == lcd ]]; then bash "$repo/scripts/patch-klipper.sh" "$k"; fi
cp "$repo/panel/defconfig" "$k/.config"
if [[ "$variant" == headless ]]; then sed -i '/^CONFIG_M1_TFT=/d' "$k/.config"; fi
make -C "$k" olddefconfig
make -C "$k" -j"${BUILD_JOBS:-2}"
python3 "$repo/scripts/package_sd_update.py" "$k/out/klipper.bin" -o "$out"
{
  printf 'variant: %s\nklipper tag: v0.14.0\nklipper revision: %s\n' "$variant" "$revision"
  printf 'project revision: %s\n' "$(git -C "$repo" rev-parse HEAD)"
  if [[ -n $(git -C "$repo" -c core.filemode=false status --porcelain --untracked-files=no) ]]; then printf 'project tracked worktree: modified\n'; else printf 'project tracked worktree: clean\n'; fi
  sha256sum "$repo/panel/klipper.patch" "$repo/panel/m1_tft.c" "$repo/panel/m1_tft.py" "$repo/panel/m1_init.py"
  sha256sum "$out/GTM32Source.bin"
  cat "$k/.config"
} > "$out/build-info.txt"
