#!/usr/bin/env bash
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
IMG="$DIR/images"
usage() {
    echo "Usage: $0 keep | clean [--confirm-wipe]" >&2
    exit 2
}

case "${1:-}" in
    keep) [ "$#" -eq 1 ] || usage ;;
    clean)
        if [ "$#" -eq 2 ] && [ "$2" = "--confirm-wipe" ]; then
            echo "Clean install confirmed. All user data will be erased."
        elif [ "$#" -eq 1 ] && [ -t 0 ]; then
            printf 'WARNING: Clean install erases userdata and metadata. Type ERASE to continue: ' >&2
            IFS= read -r answer && [ "$answer" = ERASE ] || { echo "Cancelled." >&2; exit 2; }
        else
            usage
        fi
        ;;
    *) usage ;;
esac

command -v fastboot >/dev/null || { echo "ERROR: fastboot not found in PATH"; exit 1; }
for f in vbmeta.img vbmeta_system.img dtbo.img boot.img vendor_boot.img super.img; do
    [ -f "$IMG/$f" ] || { echo "ERROR: missing $IMG/$f"; exit 1; }
done

echo "Waiting for Fastboot device and checking product..."
PROD=$(fastboot getvar product 2>&1 | awk -F': ' '/^product:/{print $2}' | tr -d '\r\n ')
echo "Detected product: $PROD"
if [ "$PROD" != "vili" ]; then
    echo "ABORT: Device is '$PROD', not 'vili'!"
    exit 2
fi

fastboot set_active a
fastboot --disable-verity --disable-verification flash vbmeta_a "$IMG/vbmeta.img"
fastboot --disable-verity --disable-verification flash vbmeta_system_a "$IMG/vbmeta_system.img"
fastboot flash dtbo_a "$IMG/dtbo.img"
fastboot flash boot_a "$IMG/boot.img"
fastboot flash vendor_boot_a "$IMG/vendor_boot.img"
fastboot flash super "$IMG/super.img"
if [ "$1" = clean ]; then
    fastboot erase userdata
    fastboot format:ext4 metadata || fastboot erase metadata
fi
fastboot reboot
echo "Done! First boot takes ~3-5 minutes."
