#!/usr/bin/env bash
set -euo pipefail

# Master Xiaomi 11T Pro (vili, SM8350) ColorOS 17 + SukiSU Nova ROM builder (Linux root)
# Supports both full clean builds and Option B fast incremental builds (only rebuilding dirty partitions).
# Usage:
#   sudo bash tools/build_rom.sh <work_dir> <repo_root> <android_jar> [--targets system,system_ext,product,vendor] [--prev-imgs <dir>] [--skip-super]

WORK="${1:-/work}"
REPO="${2:-$(cd "$(dirname "$0")/.." && pwd)}"
ANDROID_JAR="${3:-}"
shift 3 || true

TARGETS="system,system_ext,product,vendor"
PREV_IMGS=""
BUILD_SUPER=1
while [ $# -gt 0 ]; do
    case "$1" in
        --targets) TARGETS="$2"; shift 2 ;;
        --prev-imgs) PREV_IMGS="$2"; shift 2 ;;
        --skip-super) BUILD_SUPER=0; shift ;;
        *) echo "ERROR: Unknown argument: $1"; exit 1 ;;
    esac
done
TARGETS=$(python3 "$REPO/tools/rom_targets.py" "$TARGETS")

if [ -z "$ANDROID_JAR" ] || [ ! -f "$ANDROID_JAR" ]; then
    echo "ERROR: Valid android.jar path required (got: '$ANDROID_JAR')"
    exit 1
fi

want_part() {
    [[ ",$TARGETS," == *",$1,"* ]]
}

BASE_IMG="$WORK/base/img"
DONOR_IMG="$WORK/donor/img"
BUILD="/tmp/vili-cos17-build"
TREE="$BUILD/tree"
OUT="$WORK/out"
MY_MOUNTS="my_product my_manifest my_stock my_region my_heytap my_bigball my_carrier my_engineering"
SUPER_DEV_SIZE=9126805504
SUPER_GROUP_SIZE=9122611200  # 4 MiB metadata headroom
MAX_LOGICAL_TOTAL=9105000000

echo "=== Build Mode: TARGETS=[$TARGETS] PREV_IMGS=[${PREV_IMGS:-none}] BUILD_SUPER=$BUILD_SUPER ==="

echo "=== [1/10] Prepare mountpoints and mount donor + vili base (+ untouched prev) EROFS images ==="
# BUILD-01: refuse recursive deletion if any stale mountpoint remains under $BUILD.
if [ -e "$BUILD" ] && awk -v p="$BUILD" '$5 == p || index($5, p "/") == 1 { found=1; print "  STILL MOUNTED: " $5 } END { exit !found }' /proc/self/mountinfo; then
    echo "ERROR: Refusing to rm -rf $BUILD while mountpoint(s) remain active!"
    exit 1
fi
rm -rf "$BUILD" "$OUT"
mkdir -p "$TREE/system" "$TREE/system_ext" "$TREE/product" "$TREE/vendor" "$TREE/odm" "$OUT"

cleanup_mounts() {
    local rc=$?
    local failed=0
    set +e
    for m in /tmp/secilc_root/dev /tmp/secilc_root/odm /tmp/secilc_root/vendor /tmp/secilc_root/product /tmp/secilc_root/system_ext /tmp/secilc_root/system /tmp/secilc_root/apex/com.android.runtime; do
        if mountpoint -q "$m" && ! umount "$m"; then
            echo "ERROR: Failed to unmount $m" >&2
            failed=1
        fi
    done
    for p in system system_ext product vendor; do
        if mountpoint -q "$TREE/$p" && ! umount "$TREE/$p"; then
            echo "ERROR: Failed to unmount $TREE/$p" >&2
            failed=1
        fi
        if mountpoint -q "/mnt/prev_$p" && ! umount "/mnt/prev_$p"; then
            echo "ERROR: Failed to unmount /mnt/prev_$p" >&2
            failed=1
        fi
    done
    if mountpoint -q "$TREE/odm" && ! umount "$TREE/odm"; then
        echo "ERROR: Failed to unmount $TREE/odm" >&2
        failed=1
    fi
    for p in system system_ext product $MY_MOUNTS; do
        if mountpoint -q "/mnt/donor_$p" && ! umount "/mnt/donor_$p"; then
            echo "ERROR: Failed to unmount /mnt/donor_$p" >&2
            failed=1
        fi
    done
    for p in vendor odm vendor_dlkm product; do
        if mountpoint -q "/mnt/base_$p" && ! umount "/mnt/base_$p"; then
            echo "ERROR: Failed to unmount /mnt/base_$p" >&2
            failed=1
        fi
    done
    if [ "$failed" -ne 0 ]; then
        echo "ERROR: Lingering mount(s) detected during cleanup; refusing further deletion!" >&2
        if [ "$rc" -eq 0 ]; then
            exit 1
        fi
    fi
    exit "$rc"
}
trap cleanup_mounts EXIT

# Mount only needed donor images (always mount product if product or system needs it)
for p in system system_ext product; do
    if want_part "$p" || [ -z "$PREV_IMGS" ] || [ ! -f "$PREV_IMGS/${p}.img" ]; then
        mkdir -p "/mnt/donor_$p"
        mount -t erofs -o ro,loop "$DONOR_IMG/${p}.img" "/mnt/donor_$p"
    fi
done
if want_part "system"; then
    for p in $MY_MOUNTS; do
        mkdir -p "/mnt/donor_$p"
        mount -t erofs -o ro,loop "$DONOR_IMG/${p}.img" "/mnt/donor_$p"
    done
fi
for p in vendor odm vendor_dlkm product; do
    if [ -f "$BASE_IMG/${p}.img" ]; then
        mkdir -p "/mnt/base_$p"
        mount -t erofs -o ro,loop "$BASE_IMG/${p}.img" "/mnt/base_$p"
    fi
done

# Mount untouched partitions read-only from PREV_IMGS (for full policy/propctx checks without copying!)
for p in system system_ext product vendor; do
    if ! want_part "$p"; then
        if [ -z "$PREV_IMGS" ] || [ ! -f "$PREV_IMGS/${p}.img" ]; then
            echo "ERROR: Target '$p' skipped, but $PREV_IMGS/${p}.img is missing!"
            exit 1
        fi
        mkdir -p "/mnt/prev_$p"
        mount -t erofs -o ro,loop "$PREV_IMGS/${p}.img" "/mnt/prev_$p"
        mount --bind "/mnt/prev_$p" "$TREE/$p"
        echo "  [REUSE] mounted untouched $p from $PREV_IMGS/${p}.img"
    fi
done
# odm is always read-only from vili base
mount --bind /mnt/base_odm "$TREE/odm"

# Helper: edit file in-place preserving inode & security.selinux
label_as() {
    local p="$1" t="$2"
    setfattr -h -n security.selinux -v "u:object_r:${t}:s0" "$p"
}

echo "=== [2/10] Copy clean baseline trees ONLY for target partitions ==="
if want_part "system"; then
    cp -a --preserve=all /mnt/donor_system/. "$TREE/system/"
    for m in $MY_MOUNTS; do
        [ -d "$TREE/system/$m" ] || { echo "ERROR: Missing mountpoint $TREE/system/$m"; exit 1; }
        cp -a --preserve=all "/mnt/donor_${m}/." "$TREE/system/$m/"
        echo "  folded $m -> system/$m"
    done
    mkdir -p "$TREE/system/mnt/vendor" \
        "$TREE/system/mnt/vendor/persist" \
        "$TREE/system/mnt/vendor/spunvm" \
        "$TREE/system/mnt/vendor/qmcs" \
        "$TREE/system/mnt/vendor/oplusreserve"
    chown 0:0 "$TREE/system/mnt/vendor" \
        "$TREE/system/mnt/vendor/persist" \
        "$TREE/system/mnt/vendor/spunvm" \
        "$TREE/system/mnt/vendor/qmcs" \
        "$TREE/system/mnt/vendor/oplusreserve"
    chmod 755 "$TREE/system/mnt/vendor" \
        "$TREE/system/mnt/vendor/persist" \
        "$TREE/system/mnt/vendor/spunvm" \
        "$TREE/system/mnt/vendor/qmcs" \
        "$TREE/system/mnt/vendor/oplusreserve"
    label_as "$TREE/system/mnt/vendor" mnt_vendor_file
    label_as "$TREE/system/mnt/vendor/persist" mnt_vendor_file
    label_as "$TREE/system/mnt/vendor/spunvm" mnt_vendor_file
    label_as "$TREE/system/mnt/vendor/qmcs" mnt_vendor_file
    label_as "$TREE/system/mnt/vendor/oplusreserve" oppo_reserve_file
    for m in $MY_MOUNTS; do
        if [ -d "$TREE/system/$m" ]; then
            ln -sfn "/$m" "$TREE/system/mnt/vendor/$m"
            chown -h 0:0 "$TREE/system/mnt/vendor/$m"
            label_as "$TREE/system/mnt/vendor/$m" mnt_vendor_file
        fi
    done
    echo "  + created /mnt/vendor/my_* symlinks for early SetupMountNamespaces overlayfs"
fi
if want_part "system_ext"; then
    cp -a --preserve=all /mnt/donor_system_ext/. "$TREE/system_ext/"
fi
if want_part "product"; then
    cp -a --preserve=all /mnt/donor_product/. "$TREE/product/"
fi
if want_part "vendor"; then
    cp -a --preserve=all /mnt/base_vendor/. "$TREE/vendor/"
    # META-02: do not swallow getfattr errors (only ignore grep exit 1 when count is 0).
    getfattr -R -h -d -m security.capability /mnt/base_vendor > /tmp/caps_orig.txt
    getfattr -R -h -d -m security.capability "$TREE/vendor" > /tmp/caps_copy.txt
    ORIG_CAPS=$(grep -c "^security.capability=" /tmp/caps_orig.txt || [ $? -eq 1 ])
    COPY_CAPS=$(grep -c "^security.capability=" /tmp/caps_copy.txt || [ $? -eq 1 ])
    rm -f /tmp/caps_orig.txt /tmp/caps_copy.txt
    echo "  vendor security.capability count: orig=$ORIG_CAPS copy=$COPY_CAPS"
    [ "$ORIG_CAPS" = "$COPY_CAPS" ] || { echo "ERROR: security.capability count mismatch!"; exit 1; }
fi

echo "=== [3/10] Harvest vili Aperture camera, Play Store, and debloat donor ==="
if want_part "product"; then
    if [ -d /mnt/base_product/app/Aperture ]; then
        cp -a --preserve=all /mnt/base_product/app/Aperture "$TREE/product/app/"
        rm -rf "$TREE/product/app/Aperture/oat"
        echo "  + harvested product/app/Aperture"
    fi
    for ov in /mnt/base_product/overlay/*Aperture* /mnt/base_product/overlay/*aperture*; do
        if [ -e "$ov" ]; then
            cp -a --preserve=all "$ov" "$TREE/product/overlay/"
            echo "  + harvested product/overlay/$(basename "$ov")"
        fi
    done
    rm -f "$TREE"/product/overlay/*23821* "$TREE"/product/overlay/*23893* || true
fi

if want_part "system"; then
    mkdir -p "$TREE/system/my_stock/del-app/SukiSU"
    rm -f "$TREE/system/my_stock/del-app/SukiSU/SukiSU.apk"
    # With oplus.software.modify_apk_file_name enabled, OplusRemovableAppManager.copyPackageToData()
    # derives the /data/app/<dir> name from the APK stem and copies it to /data/app/<dir>/base.apk,
    # matching SukiSU Nova's throne_tracker scan (/data/app/com.sukisu.nova-*/base.apk) on clean boot.
    cp "$BASE_IMG/SukiSU_Nova.apk" "$TREE/system/my_stock/del-app/SukiSU/com.sukisu.nova-preload.apk"
    chown 0:0 "$TREE/system/my_stock/del-app/SukiSU" "$TREE/system/my_stock/del-app/SukiSU/com.sukisu.nova-preload.apk"
    chmod 755 "$TREE/system/my_stock/del-app/SukiSU"
    chmod 644 "$TREE/system/my_stock/del-app/SukiSU/com.sukisu.nova-preload.apk"
    label_as "$TREE/system/my_stock/del-app/SukiSU" system_file
    label_as "$TREE/system/my_stock/del-app/SukiSU/com.sukisu.nova-preload.apk" system_file
    echo "  + preloaded my_stock/del-app/SukiSU/com.sukisu.nova-preload.apk"

    PLAY_SRC=$(find /mnt/base_product -name "Phonesky.apk" 2>/dev/null | head -n1 || true)
    if [ -n "$PLAY_SRC" ] && [ -f "$PLAY_SRC" ]; then
        mkdir -p "$TREE/system/my_stock/del-app/Phonesky"
        cp "$PLAY_SRC" "$TREE/system/my_stock/del-app/Phonesky/Phonesky.apk"
        chown 0:0 "$TREE/system/my_stock/del-app/Phonesky" "$TREE/system/my_stock/del-app/Phonesky/Phonesky.apk"
        chmod 755 "$TREE/system/my_stock/del-app/Phonesky"
        chmod 644 "$TREE/system/my_stock/del-app/Phonesky/Phonesky.apk"
        label_as "$TREE/system/my_stock/del-app/Phonesky" system_file
        label_as "$TREE/system/my_stock/del-app/Phonesky/Phonesky.apk" system_file
        echo "  + preloaded my_stock/del-app/Phonesky/Phonesky.apk"
    fi

    for rm_dir in \
        "$TREE/system/my_product/app/OplusCamera" \
        "$TREE/system/my_product/priv-app/OplusCamera" \
        "$TREE/system/my_stock/priv-app/OplusCamera" \
        "$TREE/system/my_stock/app/OplusCamera" \
        "$TREE/system/system_ext/priv-app/OTA" \
        "$TREE/system/my_stock/priv-app/OTA" \
        "$TREE/system/my_stock/priv-app/Cota" \
        "$TREE/system/my_stock/app/SAUHelper" \
        "$TREE/system/my_product/priv-app/PlayAutoInstallConfig" \
        "$TREE/system/my_product/app/Facebook-appmanager" \
        "$TREE/system/my_product/priv-app/Facebook-installer" \
        "$TREE/system/my_product/priv-app/Facebook-services" \
        "$TREE/system/my_stock/app/BeaconLink" \
        "$TREE/system/my_stock/app/Shelper" \
        "$TREE/system/my_stock/priv-app/DCS" \
        "$TREE/system/my_stock/app/OplusPhoneActivation" \
        "$TREE/system/my_stock/app/KeKePay" \
        "$TREE/system/my_stock/app/Instant" \
        "$TREE/system/my_region/priv-app/NOTIFICATION"; do
        if [ -e "$rm_dir" ]; then
            rm -rf "$rm_dir"
            echo "  - removed ${rm_dir#$TREE/}"
        fi
    done

    # Keep donor OPPOStore and the existing OplusGames (Game Space) with their original labels.
    # OPBreathMode is Zen Space (com.oneplus.brickmode), not O Relax.
    RELAX_DIR="$TREE/system/my_stock/del-app/ORelax"
    python3 "$REPO/tools/prepare_orelax.py" "$BASE_IMG/ORelax.apk"
    install -d -o 0 -g 0 -m 0755 "$RELAX_DIR"
    install -o 0 -g 0 -m 0644 "$BASE_IMG/ORelax.apk" "$RELAX_DIR/ORelax.apk"
    label_as "$RELAX_DIR" system_file
    label_as "$RELAX_DIR/ORelax.apk" system_file

    for app in \
        AIPaper BrowserVideo FamilyGuard FinShellWallet Gamecenter \
        KeKeUserCenterMember OPBreathMode OPCommunity \
        OplusEmail OplusQuickGame PhoneManagerLite RiderMode; do
        if [ -e "$TREE/system/my_stock/del-app/$app" ]; then
            rm -rf "$TREE/system/my_stock/del-app/$app"
            echo "  - removed my_stock/del-app/$app"
        fi
    done
    rm -rf "$TREE/system/my_product/del-app/"*
    rm -f "$TREE"/system/my_product/overlay/*23821* "$TREE"/system/my_product/overlay/*23893* || true

    GMS_XML="$TREE/system/my_product/etc/config/sys_gms_download_app_whitelist.xml"
    if [ -f "$GMS_XML" ]; then
        python3 - "$GMS_XML" <<'PY'
import sys, pathlib, re
p = pathlib.Path(sys.argv[1])
s = p.read_text(encoding="utf-8", errors="ignore")
s2 = re.sub(r'<switch\s+value="disable"\s*/>', '<switch value="enable" />', s)
if s2 != s:
    with open(p, "r+", encoding="utf-8") as f:
        f.write(s2); f.truncate()
    print("  ~ enabled CN GMS default in sys_gms_download_app_whitelist.xml")
PY
    fi

    THERMAL_XML="$TREE/system/my_stock/etc/ThermalServiceConfig/sys_thermal_config.xml"
    if [ -f "$THERMAL_XML" ]; then
        python3 - "$THERMAL_XML" <<'PY'
import pathlib, re, sys
import xml.etree.ElementTree as ET
p = pathlib.Path(sys.argv[1])
s = p.read_text(encoding="utf-8")
ET.fromstring(s)
for tag in ("isOpen", "is_feature_on", "is_upload_dcs", "is_upload_log", "is_upload_errlog"):
    s = re.sub(rf'<{tag}>\s*1\s*</{tag}>', f'<{tag}>0</{tag}>', s)
root = ET.fromstring(s)
for tag in ("isOpen", "is_feature_on"):
    el = root.find(tag)
    if el is None or (el.text or "").strip() != "0":
        raise SystemExit(f"ERROR: failed to disable <{tag}> in {p}")
with open(p, "r+", encoding="utf-8") as f:
    f.write(s); f.truncate()
print("  ~ disabled ColorOS software thermal config in my_stock/etc/ThermalServiceConfig/sys_thermal_config.xml")
PY
    fi

    VINTF_XML="$TREE/system/system/etc/vintf/manifest.xml"
    if [ -f "$VINTF_XML" ]; then
        python3 - "$VINTF_XML" <<'PY'
import sys, pathlib, re
p = pathlib.Path(sys.argv[1])
s = p.read_text(encoding="utf-8", errors="ignore")
for hal in ("vendor.oplus.hardware.hummingbird", "vendor.oplus.hardware.oplusSensor", "vendor.oplus.hardware.urcc", "vendor.oplus.hardware.commondcs", "vendor.oplus.hardware.osense.client"):
    pat = re.compile(r'\s*<hal\s+format="aidl">\s*<name>' + re.escape(hal) + r'</name>.*?</hal>', re.S)
    s, n = pat.subn("", s)
    if n:
        print(f"  ~ stripped VINTF HAL declaration: {hal} ({n})")
with open(p, "r+", encoding="utf-8") as f:
    f.write(s); f.truncate()
PY
    fi

    SYS_INIT_RC="$TREE/system/system/etc/init/hw/init.rc"
    if [ -f "$SYS_INIT_RC" ]; then
        python3 - "$SYS_INIT_RC" <<'PY'
import sys, pathlib, re
p = pathlib.Path(sys.argv[1])
s = p.read_text(encoding="utf-8", errors="ignore")
pat = re.compile(r'([ \t]*class_start hal\r?\n)([ \t]*\r?\n)*([ \t]*class_start core\r?\n)')
s2, n = pat.subn(r'\3\2\1', s, count=1)
if n == 1:
    with open(p, "r+", encoding="utf-8") as f:
        f.write(s2); f.truncate()
    print("  ~ swapped class_start core before class_start hal in system/etc/init/hw/init.rc")
elif s.find("class_start core") != -1 and s.find("class_start hal") != -1 and s.find("class_start core") < s.find("class_start hal"):
    print("  ~ system/etc/init/hw/init.rc already starts core before hal")
else:
    raise SystemExit("ERROR: Could not locate class_start hal / class_start core block in system/etc/init/hw/init.rc!")
PY
    else
        echo "ERROR: Missing $SYS_INIT_RC!"
        exit 1
    fi
fi

if want_part "system_ext"; then
    rm -f "$TREE"/system_ext/overlay/*SystemUIResOverlay*238* || true
    DEBUG_RC="$TREE/system_ext/etc/init/init.oplus.debug.rc"
    if [ -f "$DEBUG_RC" ] && grep -q "^service readdump " "$DEBUG_RC"; then
        python3 - "$DEBUG_RC" <<'PY'
import sys, pathlib
p = pathlib.Path(sys.argv[1])
lines = p.read_text(encoding="utf-8", errors="ignore").splitlines(keepends=True)
out = []
for l in lines:
    out.append(l)
    if l.startswith("service readdump "):
        out.append("    disabled\n")
with open(p, "r+", encoding="utf-8") as f:
    f.write("".join(out)); f.truncate()
PY
        echo "  ~ disabled service readdump in init.oplus.debug.rc"
    fi

    LOC_RC="$TREE/system_ext/etc/init/loc_sys_service.rc"
    if [ -f "$LOC_RC" ]; then
        python3 - "$LOC_RC" <<'PY'
import sys, pathlib, re
p = pathlib.Path(sys.argv[1])
lines = p.read_text(encoding="utf-8", errors="ignore").splitlines(keepends=True)
out = []
in_svc = False
has_disabled = False
for l in lines:
    stripped = l.strip()
    if stripped.startswith("start loc_sys_service"):
        out.append(re.sub(r'^([ \t]*)start loc_sys_service', r'\1# vili-port off: start loc_sys_service', l))
        continue
    if l.startswith("service loc_sys_service "):
        in_svc = True
        has_disabled = False
        out.append(l)
        continue
    if in_svc:
        if stripped == "disabled":
            has_disabled = True
        elif l and not l[0].isspace() and not stripped.startswith("#"):
            if not has_disabled:
                out.append("    disabled\n")
            in_svc = False
    out.append(l)
if in_svc and not has_disabled:
    out.append("    disabled\n")
with open(p, "r+", encoding="utf-8") as f:
    f.write("".join(out)); f.truncate()
print("  ~ disabled loc_sys_service in system_ext/etc/init/loc_sys_service.rc")
PY
    fi

    CPT_XML="$TREE/system_ext/oplus/oplus_cpt_list.xml"
    if [ -f "$CPT_XML" ]; then
        python3 - "$CPT_XML" <<'PY'
import pathlib, re, sys
import xml.etree.ElementTree as ET
p = pathlib.Path(sys.argv[1])
s = p.read_text(encoding="utf-8")
root = ET.fromstring(s)
bcms = {el.text.strip() for el in root.findall("bcm") if el.text}
if "com.heytap.market" not in bcms:
    m = re.search(r'(?m)^([ \t]*)<bcm>[^<]+</bcm>[ \t]*\r?\n', s)
    if not m:
        raise SystemExit("ERROR: Could not locate <bcm> anchor in system_ext/oplus/oplus_cpt_list.xml")
    indent = m.group(1)
    nl = "\r\n" if "\r\n" in m.group(0) else "\n"
    ins = f"{indent}<bcm>com.heytap.market</bcm>{nl}"
    s = s[:m.end()] + ins + s[m.end():]
    root2 = ET.fromstring(s)
    if "com.heytap.market" not in {el.text.strip() for el in root2.findall("bcm") if el.text}:
        raise SystemExit("ERROR: Failed to verify <bcm>com.heytap.market</bcm> after insertion")
    with open(p, "r+", encoding="utf-8") as f:
        f.write(s); f.truncate()
    print("  ~ added <bcm>com.heytap.market</bcm> to system_ext/oplus/oplus_cpt_list.xml (OplusModelUtil CPT 740)")
else:
    print("  ~ system_ext/oplus/oplus_cpt_list.xml already has <bcm>com.heytap.market</bcm>")
PY
    else
        echo "ERROR: Missing $CPT_XML!"
        exit 1
    fi

    # Disable ColorOS horae thermal daemon (polls absent /proc/shell-temp every 5s and fabricates 39C).
    # Xiaomi hardware thermal protection (mi_thermald + vendor.thermal-hal) stays untouched and active.
    SEBP="$TREE/system_ext/etc/build.prop"
    if [ -f "$SEBP" ]; then
        python3 - "$SEBP" <<'PY'
import pathlib, sys
p = pathlib.Path(sys.argv[1])
lines = [l for l in p.read_text(encoding="utf-8", errors="ignore").splitlines() if not l.startswith("persist.sys.horae.enable=")]
lines.append("persist.sys.horae.enable=0")
with open(p, "r+", encoding="utf-8") as f:
    f.write("\n".join(lines) + "\n"); f.truncate()
print("  ~ set persist.sys.horae.enable=0 in system_ext/etc/build.prop (keeps Xiaomi mi_thermald/thermal-hal)")
PY
    else
        echo "ERROR: Missing $SEBP!"
        exit 1
    fi
fi

echo "=== [4/10] Patch vendor HALs, framework jars, SurfaceFlinger, OplusPerf, and QSPM libs ==="
MIUI_CAM_OUT="$WORK/miuicamera_out"
if want_part "system" || want_part "vendor"; then
    echo "  [MiuiCamera] Fetching, patching, compiling shim & signing Leica 6.7..."
    rm -rf "$MIUI_CAM_OUT"
    python3 "$REPO/tools/fetch_patch_miuicamera.py" \
        --work-dir "$WORK/miuicamera" \
        --out-dir "$MIUI_CAM_OUT" \
        --shim-src "$REPO/camera/shims/libgui_shim_miuicamera.c"
fi
if want_part "vendor"; then
    python3 "$REPO/tools/patch_vili_vendor_hals.py" "$TREE/vendor"
    # META-01: drop any stale fs-verity sidecars next to patched vendor ELFs.
    rm -f "$TREE/vendor/bin/hw/vendor.qti.hardware.display.composer-service.fsv_meta" \
          "$TREE/vendor/lib/hw/"audio.primary.*.so.fsv_meta \
          "$TREE/vendor/lib64/hw/"audio.primary.*.so.fsv_meta

    # Install 20 Leica LUT PNGs into vendor/etc/
    VETC_CTX=$(getfattr -h -n security.selinux --only-values "$TREE/vendor/etc/thermal-camera.conf" 2>/dev/null | tr -d '\0' || true)
    [ -n "$VETC_CTX" ] || VETC_CTX="u:object_r:vendor_configs_file:s0"
    for png in "$MIUI_CAM_OUT/vendor/etc/"*.png; do
        [ -f "$png" ] || continue
        dst="$TREE/vendor/etc/$(basename "$png")"
        install -o 0 -g 0 -m 0644 "$png" "$dst"
        setfattr -h -n security.selinux -v "$VETC_CTX" "$dst"
    done
    echo "  + installed Leica LUT PNGs into vendor/etc/ (ctx=$VETC_CTX)"

    # Append com.android.camera to vendor.camera.aux.packagelist preserving inode & xattr
    VBP="$TREE/vendor/build.prop"
    python3 - "$VBP" <<'PY'
import sys, pathlib
p = pathlib.Path(sys.argv[1])
lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()
key = "vendor.camera.aux.packagelist"
pkg = "com.android.camera"
found = False
out = []
for l in lines:
    if l.startswith(key + "="):
        found = True
        items = [x.strip() for x in l.split("=", 1)[1].split(",") if x.strip()]
        if pkg not in items:
            items.append(pkg)
        out.append(f"{key}={','.join(items)}")
    else:
        out.append(l)
if not found:
    out.append(f"{key}={pkg}")
with open(p, "r+", encoding="utf-8") as f:
    f.write("\n".join(out) + "\n")
    f.truncate()
PY

    # Label existing Xiaomi camera sphal libs as same_process_hal_file & update vendor_file_contexts
    VFC="$TREE/vendor/etc/selinux/vendor_file_contexts"
    python3 - "$TREE/vendor" "$REPO/camera/configs/vili_vendor_camera_sphal_libs.txt" "$VFC" <<'PY'
import glob, os, pathlib, re, sys
vendor_dir = pathlib.Path(sys.argv[1])
pat_file = pathlib.Path(sys.argv[2])
vfc_path = pathlib.Path(sys.argv[3])
lib64_dir = vendor_dir / "lib64"
matched: set[str] = set()
for raw in pat_file.read_text(encoding="utf-8").splitlines():
    pat = raw.strip()
    if not pat or pat.startswith("#"):
        continue
    for hit in glob.glob(str(lib64_dir / pat)):
        hp = pathlib.Path(hit)
        if hp.is_file() or hp.is_symlink():
            rel = hp.relative_to(lib64_dir).as_posix()
            matched.add(rel)
            os.setxattr(str(hp), b"security.selinux", b"u:object_r:same_process_hal_file:s0\x00", follow_symlinks=False)
print(f"  + labeled {len(matched)} existing vendor/lib64 Xiaomi camera sphal libs as same_process_hal_file")

lines = vfc_path.read_text(encoding="utf-8", errors="ignore").splitlines()
existing_lhs = {l.split()[0] for l in lines if l.strip() and not l.strip().startswith("#")}
added = 0
for rel in sorted(matched):
    esc = re.escape(rel)
    lhs = f"/(vendor|odm)/lib(64)?/{esc}"
    if lhs not in existing_lhs:
        lines.append(f"{lhs} u:object_r:same_process_hal_file:s0")
        existing_lhs.add(lhs)
        added += 1
if added:
    with open(vfc_path, "r+", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
        f.truncate()
print(f"  + appended {added} same_process_hal_file entries to vendor_file_contexts")
PY
fi
if want_part "system"; then
    # Install HyperOS 3 Leica Camera v6.7 APK, 5 ARM64 libs, and permission/public-lib configs
    CAM_DIR="$TREE/system/system/priv-app/MiuiCamera"
    rm -rf "$CAM_DIR/oat" "$CAM_DIR/MiuiCamera.apk.fsv_meta"
    mkdir -p "$CAM_DIR"
    install -o 0 -g 0 -m 0644 "$MIUI_CAM_OUT/system/priv-app/MiuiCamera/MiuiCamera.apk" "$CAM_DIR/MiuiCamera.apk"
    chown 0:0 "$CAM_DIR"
    chmod 755 "$CAM_DIR"
    label_as "$CAM_DIR" system_file
    label_as "$CAM_DIR/MiuiCamera.apk" system_file

    LIB64_CTX=$(getfattr -h -n security.selinux --only-values "$TREE/system/system/lib64/libgui.so" 2>/dev/null | tr -d '\0' || true)
    [ -n "$LIB64_CTX" ] || LIB64_CTX="u:object_r:system_lib_file:s0"
    for so in "$MIUI_CAM_OUT/system/lib64/"*.so; do
        dst="$TREE/system/system/lib64/$(basename "$so")"
        install -o 0 -g 0 -m 0644 "$so" "$dst"
        setfattr -h -n security.selinux -v "$LIB64_CTX" "$dst"
    done
    echo "  + installed MiuiCamera.apk and 5 ARM64 libs (ctx=$LIB64_CTX)"

    mkdir -p "$TREE/system/system/etc/permissions" "$TREE/system/system/etc/default-permissions" "$TREE/system/system/etc/sysconfig"
    for pair in \
        "public.libraries-xiaomi.txt:etc/public.libraries-xiaomi.txt" \
        "privapp-permissions-miuicamera.xml:etc/permissions/privapp-permissions-miuicamera.xml" \
        "default-permissions-miuicamera.xml:etc/default-permissions/default-permissions-miuicamera.xml" \
        "miuicamera-hiddenapi-package-whitelist.xml:etc/sysconfig/miuicamera-hiddenapi-package-whitelist.xml"; do
        src_name="${pair%%:*}"; dst_rel="${pair#*:}"
        dst="$TREE/system/system/$dst_rel"
        install -o 0 -g 0 -m 0644 "$REPO/camera/configs/$src_name" "$dst"
        label_as "$dst" system_file
    done
    echo "  + installed MiuiCamera permissions, default-permissions, sysconfig & public.libraries-xiaomi.txt"

    python3 "$REPO/tools/patch_oplus_services.py" "$TREE/system/system/framework/oplus-services.jar"
    rm -f "$TREE/system/system/framework/oat/"*/oplus-services.* "$TREE/system/system/framework/oplus-services.jar.fsv_meta"

    python3 "$REPO/tools/patch_services_soundtrigger.py" "$TREE/system/system/framework/services.jar"
    rm -f "$TREE/system/system/framework/oat/"*/services.* "$TREE/system/system/framework/services.jar.fsv_meta"

    SF="$TREE/system/system/bin/surfaceflinger"
    python3 -I "$REPO/tools/patch_sf_waits.py" "$SF" /tmp/sf.new
    cat /tmp/sf.new > "$SF"
    rm -f /tmp/sf.new "${SF}.fsv_meta"

    python3 "$REPO/tools/patch_oplus_perf_waits.py" --min-patched 4 "$TREE/system/system"
fi
if want_part "system_ext"; then
    for qlib in libupdateprof.qti.so libtrigger-handler.so; do
        F="$TREE/system_ext/lib64/$qlib"
        if [ -f "$F" ]; then
            python3 "$REPO/tools/patch_qspm_waits.py" "$F"
            rm -f "${F}.fsv_meta"
        fi
    done

    python3 "$REPO/tools/patch_oplus_perf_waits.py" --min-patched 0 "$TREE/system_ext"

    python3 "$REPO/tools/patch_oplus_telephony.py" "$TREE/system_ext/framework/oplus-telephony-common.jar"
    rm -f "$TREE/system_ext/framework/oat/"*/oplus-telephony-common.* "$TREE/system_ext/framework/oplus-telephony-common.jar.fsv_meta"

    CS_EXT="$TREE/system_ext/lib64/libcsextimpl.so"
    if [ -f "$CS_EXT" ]; then
        python3 "$REPO/tools/patch_camera_ext_waits.py" "$CS_EXT"
        rm -f "${CS_EXT}.fsv_meta"
    fi
fi

echo "=== [5/10] Build & install ViliFrameworkOverlay.apk + zz_vili_port.rc ==="
if want_part "product"; then
    mkdir -p "$TREE/product/overlay/ViliFrameworkOverlay"
    python3 "$REPO/tools/build_vili_overlay.py" \
        "$REPO/overlays/ViliFrameworkOverlay" \
        /mnt/base_product \
        "$ANDROID_JAR" \
        "$TREE/product/overlay/ViliFrameworkOverlay/ViliFrameworkOverlay.apk"
    chown 0:0 "$TREE/product/overlay/ViliFrameworkOverlay" "$TREE/product/overlay/ViliFrameworkOverlay/ViliFrameworkOverlay.apk"
    chmod 755 "$TREE/product/overlay/ViliFrameworkOverlay"
    chmod 644 "$TREE/product/overlay/ViliFrameworkOverlay/ViliFrameworkOverlay.apk"
    label_as "$TREE/product/overlay/ViliFrameworkOverlay" system_file
    label_as "$TREE/product/overlay/ViliFrameworkOverlay/ViliFrameworkOverlay.apk" system_file

    mkdir -p "$TREE/product/overlay/ViliOplusFrameworkOverlay"
    python3 "$REPO/tools/build_vili_overlay.py" \
        "$REPO/overlays/ViliOplusFrameworkOverlay" \
        /mnt/base_product \
        "$ANDROID_JAR" \
        "$TREE/product/overlay/ViliOplusFrameworkOverlay/ViliOplusFrameworkOverlay.apk"
    chown 0:0 "$TREE/product/overlay/ViliOplusFrameworkOverlay" "$TREE/product/overlay/ViliOplusFrameworkOverlay/ViliOplusFrameworkOverlay.apk"
    chmod 755 "$TREE/product/overlay/ViliOplusFrameworkOverlay"
    chmod 644 "$TREE/product/overlay/ViliOplusFrameworkOverlay/ViliOplusFrameworkOverlay.apk"
    label_as "$TREE/product/overlay/ViliOplusFrameworkOverlay" system_file
    label_as "$TREE/product/overlay/ViliOplusFrameworkOverlay/ViliOplusFrameworkOverlay.apk" system_file

    AUDIO_POLICY=""
    for cand in \
        /vendor/etc/audio/sku_lahaina/audio_policy_configuration.xml \
        /vendor/etc/audio/sku_lahaina_qssi/audio_policy_configuration.xml \
        /vendor/etc/audio/audio_policy_configuration.xml \
        /vendor/etc/audio_policy_configuration.xml; do
        if [ -f "$TREE$cand" ]; then
            AUDIO_POLICY="$cand"
            break
        fi
    done
    [ -n "$AUDIO_POLICY" ] || { echo "ERROR: Could not find audio_policy_configuration.xml!"; exit 1; }
    echo "  Detected vili audio policy: $AUDIO_POLICY"

    sed "s|__AUDIO_POLICY_PATH__|$AUDIO_POLICY|g" "$REPO/init/zz_vili_port.rc" > "$TREE/product/etc/init/zz_vili_port.rc"
    chown 0:0 "$TREE/product/etc/init/zz_vili_port.rc"
    chmod 644 "$TREE/product/etc/init/zz_vili_port.rc"
    label_as "$TREE/product/etc/init/zz_vili_port.rc" system_file

    # BUG-11: keep the signed vendor APK and its JNI dependencies in place.
    install -o 0 -g 0 -m 0644 "$REPO/init/vili_cne_network.sh" "$TREE/product/etc/vili_cne_network.sh"
    label_as "$TREE/product/etc/vili_cne_network.sh" system_file

    # TASK-1: seed missing ColorOS dark mode default so Contacts NightModeUtils never recurses.
    install -o 0 -g 0 -m 0644 "$REPO/init/vili_boot_defaults.sh" "$TREE/product/etc/vili_boot_defaults.sh"
    label_as "$TREE/product/etc/vili_boot_defaults.sh" system_file
fi

echo "=== [6/10] Patch build.prop identity, centered cutout, 120Hz, and feature XMLs ==="
if want_part "system"; then
    python3 "$REPO/tools/patch_vili_system.py" "$TREE/system/system"
    MMBP="$TREE/system/my_manifest/build.prop"
    python3 - "$MMBP" <<'PY'
import sys, pathlib
p = pathlib.Path(sys.argv[1])
lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()
drop = (
    "ro.product.first_api_level=", "ro.product.vendor.", "ro.product.odm.",
    "ro.product.bootimage.", "ro.product.device=", "ro.product.name=",
    "ro.product.model=", "ro.product.oplus_model=", "ro.product.marketname=",
    "ro.product.manufacturer=",
    "ro.product.brand=", "ro.product.brand.sub=",
    "ro.vendor.oplus.market.name=", "ro.vendor.oplus.market.enname=",
)
out = [l for l in lines if not l.startswith(drop)]
out += [
    "# vili ColorOS 17 port overrides",
    "ro.product.brand=OnePlus",
    "ro.product.brand.sub=OnePlus",
    "ro.product.manufacturer=OnePlus",
    "ro.product.device=vili",
    "ro.product.name=vili",
    "ro.product.model=2107113SG",
    # Per-app OplusModelUtil (CPT 740 <bcm>) model override for com.heytap.market without altering global ro.product.model
    "ro.product.oplus_model=PJZ110",
    "ro.product.marketname=Xiaomi 11T Pro",
    "ro.vendor.oplus.market.name=Xiaomi 11T Pro",
    "ro.vendor.oplus.market.enname=Xiaomi 11T Pro",
]
with open(p, "r+", encoding="utf-8") as f:
    f.write("\n".join(out) + "\n"); f.truncate()
PY

    MPBP="$TREE/system/my_product/build.prop"
    python3 - "$MPBP" <<'PY'
import sys, pathlib
p = pathlib.Path(sys.argv[1])
lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()
set_kv = {
    "ro.sf.lcd_density": "440",
    "ro.oplus.display.screenhole.positon": "513,24:567,78",
    "ro.oplus.display.screen.heteromorphism": "513,24:567,78",
    "ro.oplus.fusionlight": "false",
    "persist.sys.block.fingerprint": "false",
    "ro.oplus.display.vrr": "0",
    "ro.oplus.display.ltpo": "0",
    "ro.vendor.display.adfr": "0",
    "persist.oplus.display.vrr": "0",
    "persist.oplus.display.vrr.adfr": "0",
    "persist.oplus.display.vrr.pdfr": "0",
    "persist.oplus.display.pixelworks": "0",
}
drop_prefixes = (
    "ro.oplus.display.vrr",
    "ro.oplus.display.resolution.",
    "ro.oplus.display.wm_size_resolution_switch.",
    "ro.oplus.resolution.",
    "ro.oplus.density.fhd_default",
    "ro.oplus.density.qhd_default",
    "ro.density.screenzoom.",
    "ro.oplus.lcd.display.screen.underlightsensor.",
    "ro.lcd.display.screen.underlightsensor.",
    "ro.display.underscreen.lightsensor.",
    "ro.vendor.display.sensortype",
    "persist.oplus.display.vrr",
    "persist.oplus.display.pixelworks",
    # TASK-D: stop AudioEffectCenter BootCompletedReceiver from launching AudioxService 3s recreate loop
    # (audiox_merge UUID 41f6c0f4-... does not exist on Xiaomi vendor; keeps audioeffect_support & dualspk intact).
    "ro.oplus.audio.effect.type",
)
out = []
for l in lines:
    k = l.split("=", 1)[0] if "=" in l else ""
    if k in set_kv or k.startswith(drop_prefixes):
        continue
    out.append(l)
for k, v in set_kv.items():
    out.append(f"{k}={v}")
with open(p, "r+", encoding="utf-8") as f:
    f.write("\n".join(out) + "\n"); f.truncate()
PY

    python3 - "$TREE/system" <<'PY'
import glob, re, sys
import xml.etree.ElementTree as ET
root = sys.argv[1]
disable_sub = (
    "fingerprint.optical",
    "fingerprint.udfps",
    "fingerprint.ultrasonic",
    "back.touch.fingerprint",
    "audio.voice_wakeup_",
    "speechassist.oneshot.support",
    "oplus.software.display.origin_roundcorner_support",
    "oplus.software.display.wcg_2.0_support",
    "oplus.software.display.resolution_switch_support",
    "oplus.software.app_resolution_switch",
    "oplus.software.app_resolution_auto",
    "oplus.software.display.adfr",
    "oplus.software.display.screen_select",
    "oplus.software.display.dual_lightsensor_support",
    "oplus.software.display.dual_sensor_support",
    "oplus.software.radio.nsa_signal_optim",
    # TASK-D: disable absent AudioX & combined effects while keeping generic audioeffect_support active.
    "oplus.software.audio.audiox_support",
    "oplus.software.audio.effect.combined",
    "oplus.software.radio.virtualmodem_support",
)
for fpath in glob.glob(root + "/my_*/etc/**/*.xml", recursive=True):
    try:
        s = open(fpath, encoding="utf-8").read()
    except (UnicodeDecodeError, IsADirectoryError, FileNotFoundError):
        continue
    if "oplus-feature" not in s and "feature" not in s:
        continue
    # XML-01: handle both paired <feature ...>...</feature> and self-closing <feature .../> tags.
    def repl(m):
        nm = m.group(2) if m.group(2) is not None else m.group(4)
        if nm is None:
            return m.group(0)
        if any(sub in nm for sub in disable_sub):
            return f"<!-- vili-port off: {nm} -->"
        return m.group(0)
    feat_pat = (
        r'<!--.*?-->'
        r'|<((?:oplus-)?)feature\s+[^>]*?\bname="([^"]+)"[^/>]*>(?:(?!<(?:oplus-)?feature\b).)*?</\1feature>'
        r'|<((?:oplus-)?)feature\s+[^>]*?\bname="([^"]+)"[^>]*/\s*>'
    )
    t = re.sub(feat_pat, repl, s, flags=re.S)
    if t != s:
        try:
            ET.fromstring(t)
        except ET.ParseError as exc:
            raise SystemExit(f"ERROR: XML-01 produced malformed XML in {fpath}: {exc}")
        with open(fpath, "r+", encoding="utf-8") as h:
            h.write(t); h.truncate()
add_feats = [
    "oplus.software.side_fingerprint",
    "oplus.software.radio.jp_signal_strength",
    "oplus.software.radio.signal_smooth_disabled",
    "oplus.software.modify_apk_file_name",
]
for feat_xml in (
    root + "/my_product/etc/permissions/oplus.feature.android.xml",
    root + "/my_product/etc/extension/com.oplus.oplus-feature.xml",
):
    try:
        s = open(feat_xml, encoding="utf-8").read()
    except FileNotFoundError:
        continue
    s_nc = re.sub(r"<!--.*?-->", "", s, flags=re.S)
    ins = "".join(
        f'    <oplus-feature name="{fn}" /> <!-- vili-port -->\n'
        for fn in add_feats
        if f'name="{fn}"' not in s_nc
    )
    if ins:
        idx = s.rstrip().rfind("</")
        if idx == -1:
            raise SystemExit(f"ERROR: Missing closing XML tag in {feat_xml}")
        s = s[:idx] + ins + s[idx:]
        try:
            ET.fromstring(s)
        except ET.ParseError as exc:
            raise SystemExit(f"ERROR: XML-01 produced malformed XML in {feat_xml}: {exc}")
        with open(feat_xml, "r+", encoding="utf-8") as h:
            h.write(s); h.truncate()
        print(f"  + appended vili oplus-features to {feat_xml[len(root)+1:]}")
PY
fi

if want_part "product"; then
    PBP="$TREE/product/etc/build.prop"
    python3 - "$PBP" <<'PY'
import sys, pathlib
p = pathlib.Path(sys.argv[1])
lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()
drop_prefixes = (
    "persist.sys.usb.config=",
    "persist.service.adb.enable=",
    "persist.sys.adb.enable=",
    "ro.logd.size=",
    "ro.logd.size.main=",
    "ro.logd.size.system=",
    "ro.logd.size.crash=",
    "ro.logd.size.events=",
    "persist.logd.audit.rate=",
    # vili kernel 5.4 has CONFIG_VSOCKETS=n; traced fails with EAFNOSUPPORT on vsock relay endpoint.
    "traced.relay_producer_port=",
)
lines = [l for l in lines if not l.startswith(drop_prefixes)]
lines += [
    "# vili ColorOS 17 port defaults",
    "persist.sys.usb.config=mtp,adb",
    "persist.service.adb.enable=1",
    "persist.sys.adb.enable=1",
    "ro.logd.size=8M",
    "ro.logd.size.main=8M",
    "ro.logd.size.system=4M",
    "ro.logd.size.crash=4M",
    "ro.logd.size.events=2M",
    "persist.logd.audit.rate=0",
]
with open(p, "r+", encoding="utf-8") as f:
    f.write("\n".join(lines) + "\n"); f.truncate()
PY
fi

echo "=== [7/10] Reconcile property_contexts, genfscon, file_contexts, and SELinux CIL ==="
for pair in \
    "system:$TREE/system/system/etc/selinux/plat_property_contexts" \
    "system_ext:$TREE/system_ext/etc/selinux/system_ext_property_contexts" \
    "product:$TREE/product/etc/selinux/product_property_contexts"; do
    part="${pair%%:*}"; tgt="${pair#*:}"
    if want_part "$part" && [ -f "$tgt" ]; then
        OLD_CTX=$(getfattr -h -n security.selinux --only-values "$tgt" 2>/dev/null | tr -d '\0' || true)
        python3 "$REPO/tools/propctx_check.py" --drop "$tgt" \
            "$TREE/vendor/etc/selinux/vendor_property_contexts" \
            "$TREE/odm/etc/selinux/odm_property_contexts"
        [ -n "$OLD_CTX" ] && setfattr -h -n security.selinux -v "$OLD_CTX" "$tgt"
    fi
done

if want_part "system"; then
    for g in "$TREE/system/system/etc/selinux"/plat_sepolicy_genfs_*.cil; do
        [ -f "$g" ] || continue
        before=$(grep -c "^(genfscon" "$g" || true)
        python3 - "$g" "$TREE/vendor/etc/selinux/vendor_sepolicy.cil" "$TREE/odm/etc/selinux/odm_sepolicy.cil" > /tmp/genfs.new <<'PY'
import re, sys
key = lambda l: re.match(r'\(genfscon (\S+) "([^"]+)"', l)
taken = set()
for f in sys.argv[2:]:
    try:
        for l in open(f, errors="ignore"):
            m = key(l)
            if m: taken.add(m.groups())
    except FileNotFoundError:
        pass
for l in open(sys.argv[1], errors="ignore"):
    m = key(l)
    if m and m.groups() in taken:
        continue
    sys.stdout.write(l)
PY
        cat /tmp/genfs.new > "$g"; rm -f /tmp/genfs.new
        after=$(grep -c "^(genfscon" "$g" || true)
        echo "  $(basename "$g"): $before -> $after genfscon rules"
    done
fi

VER=$(tr -d '\r\n' < "$TREE/vendor/etc/selinux/plat_sepolicy_vers.txt")
echo "  vili vendor plat_sepolicy_vers = $VER"
CIL_REFS=(
    "$TREE/system/system/etc/selinux/plat_sepolicy.cil"
    "$TREE/system/system/etc/selinux/mapping/${VER}.cil"
    "$TREE/system/system/etc/selinux/mapping/${VER}.compat.cil"
    "$TREE/system_ext/etc/selinux/system_ext_sepolicy.cil"
    "$TREE/system_ext/etc/selinux/mapping/${VER}.cil"
    "$TREE/system_ext/etc/selinux/mapping/${VER}.compat.cil"
    "$TREE/product/etc/selinux/product_sepolicy.cil"
    "$TREE/product/etc/selinux/mapping/${VER}.cil"
    "$TREE/vendor/etc/selinux/plat_pub_versioned.cil"
    "$TREE/vendor/etc/selinux/vendor_sepolicy.cil"
    "$TREE/odm/etc/selinux/odm_sepolicy.cil"
)

if want_part "product"; then
    PROD_FC="$TREE/product/etc/selinux/product_file_contexts"
    if [ -f "$PROD_FC" ] && [ -f "$REPO/sepolicy/vili_product_file_contexts" ]; then
        python3 - "$PROD_FC" "$REPO/sepolicy/vili_product_file_contexts" <<'PY'
import sys, pathlib
fc = pathlib.Path(sys.argv[1])
extra = [l.strip() for l in pathlib.Path(sys.argv[2]).read_text(encoding="utf-8").splitlines() if l.strip()]
lines = fc.read_text(encoding="utf-8", errors="ignore").splitlines()
for e in extra:
    key = e.split()[0]
    if not any(l.strip().startswith(key + " ") or l.strip().startswith(key + "\t") for l in lines):
        lines.append(e)
with open(fc, "r+", encoding="utf-8") as f:
    f.write("\n".join(lines) + "\n"); f.truncate()
PY
    else
        echo "ERROR: Missing product_file_contexts or vili_product_file_contexts!"; exit 1
    fi
    python3 "$REPO/tools/filter_cil_rules.py" "$REPO/sepolicy/vili_sepolicy.cil" /tmp/vili_filtered.cil "${CIL_REFS[@]}"
    cat /tmp/vili_filtered.cil >> "$TREE/product/etc/selinux/product_sepolicy.cil"
    rm -f /tmp/vili_filtered.cil
fi

echo "=== [8/10] Run offline verification & ColorOS 17 ARM64 secilc policy compile ==="
python3 "$REPO/tools/verify_rom_offline.py" --targets "$TARGETS" "$TREE" "$REPO"

rm -rf /tmp/rt_apex /tmp/secilc_root
mkdir -p /tmp/rt_apex /tmp/secilc_root/{system,system_ext,product,vendor,odm,tmp,dev,usr/bin,apex/com.android.runtime}
cp /usr/bin/qemu-aarch64-static /tmp/secilc_root/usr/bin/qemu-aarch64-static
chmod 755 /tmp/secilc_root/usr/bin/qemu-aarch64-static
RT_APEX="$TREE/system/system/apex/com.android.runtime.apex"
if [ -f "$RT_APEX" ]; then
    unzip -q -o "$RT_APEX" apex_payload.img -d /tmp/rt_apex
    mount -o ro,loop /tmp/rt_apex/apex_payload.img /tmp/secilc_root/apex/com.android.runtime
fi
mount --bind "$TREE/system/system" /tmp/secilc_root/system
mount --bind "$TREE/system_ext" /tmp/secilc_root/system_ext
mount --bind "$TREE/product" /tmp/secilc_root/product
mount --bind "$TREE/vendor" /tmp/secilc_root/vendor
mount --bind "$TREE/odm" /tmp/secilc_root/odm
mount --bind /dev /tmp/secilc_root/dev

SECILC_ARGS=(-m -M true -G -N -c 33)
for f in "${CIL_REFS[@]}"; do
    if [ -f "$f" ]; then
        if [[ "$f" == "$TREE/system/system/"* ]]; then
            SECILC_ARGS+=("/system/${f#$TREE/system/system/}")
        else
            SECILC_ARGS+=("${f#$TREE}")
        fi
    fi
done
for pver in 31 32 33; do
    RUN_ARGS=(); skip_next=0
    for a in "${SECILC_ARGS[@]}"; do
        if [ "$skip_next" = "1" ]; then RUN_ARGS+=("$pver"); skip_next=0; continue; fi
        if [ "$a" = "-c" ]; then RUN_ARGS+=("-c"); skip_next=1; continue; fi
        RUN_ARGS+=("$a")
    done
    chroot /tmp/secilc_root /usr/bin/qemu-aarch64-static /system/bin/secilc \
        "${RUN_ARGS[@]}" -o "/tmp/sepolicy_${pver}" -f /dev/null
    echo "  [PASS] secilc -c $pver compiled OK: $(stat -c%s "/tmp/secilc_root/tmp/sepolicy_${pver}") bytes"
done

for d in /tmp/secilc_root/dev /tmp/secilc_root/odm /tmp/secilc_root/vendor /tmp/secilc_root/product /tmp/secilc_root/system_ext /tmp/secilc_root/system /tmp/secilc_root/apex/com.android.runtime; do
    mountpoint -q "$d" && umount "$d" || true
done
rm -rf /tmp/rt_apex /tmp/secilc_root

echo "=== [9/10] Pack ONLY modified EROFS images (-zlz4hc -C65536 -T0) ==="
for part in system system_ext product vendor; do
    if want_part "$part"; then
        echo "  Packing ${part}.img ..."
        mkfs.erofs -zlz4hc -C65536 -T0 "$OUT/${part}.img" "$TREE/$part" >"/tmp/mkfs_${part}.log" 2>&1
        fsck.erofs "$OUT/${part}.img"
        echo "  [PASS] fsck.erofs ${part}.img: $(stat -c%s "$OUT/${part}.img") bytes"
    elif [ "$BUILD_SUPER" = "1" ]; then
        cp "$PREV_IMGS/${part}.img" "$OUT/${part}.img"
        echo "  [REUSE] ${part}.img: $(stat -c%s "$OUT/${part}.img") bytes"
    fi
done

if [ "$BUILD_SUPER" != "1" ]; then
    echo "=== BUILD_ROM.SH COMPLETE (incremental partitions only, skipped super.img) ==="
    exit 0
fi

cp "$BASE_IMG/odm.img" "$OUT/odm.img"
cp "$BASE_IMG/vendor_dlkm.img" "$OUT/vendor_dlkm.img"

S_SZ=$(stat -c%s "$OUT/system.img")
SE_SZ=$(stat -c%s "$OUT/system_ext.img")
P_SZ=$(stat -c%s "$OUT/product.img")
V_SZ=$(stat -c%s "$OUT/vendor.img")
VD_SZ=$(stat -c%s "$OUT/vendor_dlkm.img")
O_SZ=$(stat -c%s "$OUT/odm.img")
TOTAL=$(( S_SZ + SE_SZ + P_SZ + V_SZ + VD_SZ + O_SZ ))

echo "=== SUPER PARTITION SIZE BUDGET ==="
printf "  system.img      : %8.1f MiB (%d bytes)\n" "$(awk "BEGIN{print $S_SZ/1048576}")" "$S_SZ"
printf "  system_ext.img  : %8.1f MiB (%d bytes)\n" "$(awk "BEGIN{print $SE_SZ/1048576}")" "$SE_SZ"
printf "  product.img     : %8.1f MiB (%d bytes)\n" "$(awk "BEGIN{print $P_SZ/1048576}")" "$P_SZ"
printf "  vendor.img      : %8.1f MiB (%d bytes)\n" "$(awk "BEGIN{print $V_SZ/1048576}")" "$V_SZ"
printf "  vendor_dlkm.img : %8.1f MiB (%d bytes)\n" "$(awk "BEGIN{print $VD_SZ/1048576}")" "$VD_SZ"
printf "  odm.img         : %8.1f MiB (%d bytes)\n" "$(awk "BEGIN{print $O_SZ/1048576}")" "$O_SZ"
printf "  TOTAL           : %8.1f MiB / %.1f MiB limit (headroom: %.1f MiB)\n" \
    "$(awk "BEGIN{print $TOTAL/1048576}")" \
    "$(awk "BEGIN{print $MAX_LOGICAL_TOTAL/1048576}")" \
    "$(awk "BEGIN{print ($MAX_LOGICAL_TOTAL-$TOTAL)/1048576}")"
[ "$TOTAL" -le "$MAX_LOGICAL_TOTAL" ] || { echo "ERROR: Exceeds super limit!"; exit 1; }

echo "=== [10/10] Build Virtual A/B sparse super.img via lpmake ==="
lpmake \
    --metadata-size 65536 \
    --super-name super \
    --metadata-slots 3 \
    --virtual-ab \
    --device "super:${SUPER_DEV_SIZE}" \
    --group "qti_dynamic_partitions_a:${SUPER_GROUP_SIZE}" \
    --group "qti_dynamic_partitions_b:0" \
    --partition "system_a:readonly:${S_SZ}:qti_dynamic_partitions_a" --image "system_a=$OUT/system.img" \
    --partition "system_ext_a:readonly:${SE_SZ}:qti_dynamic_partitions_a" --image "system_ext_a=$OUT/system_ext.img" \
    --partition "product_a:readonly:${P_SZ}:qti_dynamic_partitions_a" --image "product_a=$OUT/product.img" \
    --partition "vendor_a:readonly:${V_SZ}:qti_dynamic_partitions_a" --image "vendor_a=$OUT/vendor.img" \
    --partition "vendor_dlkm_a:readonly:${VD_SZ}:qti_dynamic_partitions_a" --image "vendor_dlkm_a=$OUT/vendor_dlkm.img" \
    --partition "odm_a:readonly:${O_SZ}:qti_dynamic_partitions_a" --image "odm_a=$OUT/odm.img" \
    --sparse \
    --output "$OUT/super.img"

ls -lh "$OUT/super.img"
python3 - "$OUT/super.img" <<'PY'
import struct, sys
magic = struct.unpack("<I", open(sys.argv[1], "rb").read(4))[0]
assert magic == 0xED26FF3A, f"Bad sparse magic: {magic:#x}"
print(f"  [PASS] super.img sparse magic verified: {magic:#x}")
PY
echo "=== BUILD_ROM.SH COMPLETE ==="
