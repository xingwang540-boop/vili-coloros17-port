#!/system/bin/sh
# TASK-1: Seed missing ColorOS 17 default dark mode background luminance.
# Contacts NightModeUtils (d65.n -> lq6.c -> d65.f -> d65.h -> d65.g) recurses infinitely
# when Settings.System.DarkMode_BackgroundMaxL_System is null (-1.0f sentinel).
# OplusActivityTaskManagerService defaults this key to 8.0f (Medium) without persisting it.
set -eu
key=DarkMode_BackgroundMaxL_System
default_val=8.0

fail() {
    echo "vili-boot-defaults: $1" >&2
    exit 1
}

[ "$(getprop ro.product.vendor.device)" = vili ] && [ "$(getprop ro.build.version.sdk)" = 37 ] ||
    fail "unexpected device or SDK"

cur=$(cmd settings get system "$key")
case "${1:-}" in
    --inspect)
        printf '%s=%s\n' "$key" "$cur"
        exit 0
        ;;
    --apply)
        case "$cur" in
            null|'')
                ;;
            *)
                exit 0
                ;;
        esac
        ;;
    *)
        fail "expected --inspect or --apply"
        ;;
esac

[ "$(cmd settings get system "$key")" = "$cur" ] || fail "concurrent change"
cmd settings put system "$key" "$default_val"
after=$(cmd settings get system "$key")
[ "$after" = "$default_val" ] || fail "read-back mismatch: got '$after'"
