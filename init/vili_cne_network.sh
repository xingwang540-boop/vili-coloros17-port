#!/system/bin/sh
# BUG-11: CNE needs restricted cellular IMS requests. Run once as shell, never as init.
set -eu
key=uids_allowed_on_restricted_networks
pkg=com.qualcomm.qti.cne

fail() {
    echo "vili-cne: $1" >&2
    exit 1
}

valid_list() {
    case "$1" in
        null|'') return 0 ;;
        *[!0-9\;]*|\;*|*\;|*\;\;*) return 1 ;;
    esac
}

[ "$(getprop ro.product.vendor.device)" = vili ] && [ "$(getprop ro.build.version.sdk)" = 37 ] ||
    fail "unexpected device or SDK"

# A system privapp allowlist alone cannot grant a normal /vendor/app package.
# Resolve user 0 on every installation. All packages in this UID gain access.
row=$(cmd package list packages --user 0 -f -U "$pkg")
uid=${row##* uid:}
case "$uid" in 1[0-9][0-9][0-9][0-9]) ;; *) fail "invalid CNE UID" ;; esac
[ "$row" = "package:/vendor/app/CneApp/CneApp.apk=$pkg uid:$uid" ] || fail "unexpected CNE path"
members=$(cmd package list packages --user 0 -u -f -U --uid "$uid" | LC_ALL=C sort)
[ "$members" = "package:/vendor/app/CACertService/CACertService.apk=vendor.qti.hardware.cacert.server uid:$uid
package:/vendor/app/CneApp/CneApp.apk=$pkg uid:$uid
package:/vendor/app/IWlanService/IWlanService.apk=vendor.qti.iwlan uid:$uid" ] || fail "unexpected UID membership"

sha256sum -c - >/dev/null <<'APKS' || fail "unexpected vendor APK"
7a5d839e32b26858d3cc823ac36f1800e3e41773ccec2f8fb0e77e6125b94776  /vendor/app/CACertService/CACertService.apk
52cb48a5053b48c51868b5832e8252b892a35e5b0af85d4f874ed5d392b83e57  /vendor/app/CneApp/CneApp.apk
45cb20244d3b0f2930f79a4ca9a3e354d23272cd62b5f8e3bdbba839fc52daea  /vendor/app/IWlanService/IWlanService.apk
APKS

old=$(cmd settings get global "$key")
valid_list "$old" || fail "malformed UID list"
case "${1:-}" in
    --inspect|--apply)
        if [ "$1" = --apply ]; then
            [ "$#" = 1 ] || [ "$2" = "$uid:$old" ] || fail "snapshot changed"
            case ";$old;" in *";$uid;"*) exit 0 ;; esac
        fi
        access=missing
        for perm in CONNECTIVITY_USE_RESTRICTED_NETWORKS CONNECTIVITY_INTERNAL; do
            result=$(dumpsys package check-permission "android.permission.$perm" "$pkg" 0 |
                grep -E '^-?[0-9]+$' | head -1)
            case "$result" in 0) access=$perm; break ;; -1) ;; *) fail "cannot verify $perm" ;; esac
        done
        if [ "$1" = --inspect ]; then
            printf '%s:%s:%s\n' "$uid" "$old" "$access"
            exit 0
        fi
        [ "$access" = missing ] || exit 0
        case "$old" in null|'') new=$uid ;; *) new="$old;$uid" ;; esac
        ;;
    --rollback)
        [ "$#" = 3 ] && [ "$2" = "$uid" ] && valid_list "$3" || fail "invalid backup"
        new=$3
        [ "$old" != "$new" ] || exit 0
        case "$new" in null|'') expected=$uid ;; *) expected="$new;$uid" ;; esac
        [ "$old" = "$expected" ] || fail "UID list changed since apply"
        ;;
    *) fail "expected --inspect, --apply or --rollback" ;;
esac

[ "$(cmd settings get global "$key")" = "$old" ] || fail "concurrent change"
if [ "$new" = null ]; then
    cmd settings delete global "$key" >/dev/null
else
    cmd settings put global "$key" "$new"
fi
[ "$(cmd settings get global "$key")" = "$new" ] || fail "setting read-back mismatch"
