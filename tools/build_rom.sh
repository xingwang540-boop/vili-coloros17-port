#!/usr/bin/env bash
set -euo pipefail

# Master Xiaomi 11T Pro (vili, SM8350) ColorOS 17 + SukiSU Nova ROM builder (Linux root)
# Usage: sudo bash tools/build_rom.sh <work_dir> <repo_root> <android_jar>

WORK="${1:-/work}"
REPO="${2:-$(cd "$(dirname "$0")/.." && pwd)}"
ANDROID_JAR="${3:-}"
if [ -z "$ANDROID_JAR" ] || [ ! -f "$ANDROID_JAR" ]; then
    echo "ERROR: Valid android.jar path required (got: '$ANDROID_JAR')"
    exit 1
fi

BASE_IMG="$WORK/base/img"
DONOR_IMG="$WORK/donor/img"
BUILD="/tmp/vili-cos17-build"
TREE="$BUILD/tree"
OUT="$WORK/out"
MY_MOUNTS="my_product my_manifest my_stock my_region my_heytap my_bigball my_carrier my_engineering"
SUPER_DEV_SIZE=9126805504
SUPER_GROUP_SIZE=9122611200  # 4 MiB metadata headroom
MAX_LOGICAL_TOTAL=9105000000

echo "=== [1/10] Prepare mountpoints and mount donor + vili base EROFS images ==="
rm -rf "$BUILD" "$OUT"
mkdir -p "$TREE/system" "$TREE/system_ext" "$TREE/product" "$TREE/vendor" "$TREE/odm" "$OUT"

cleanup_mounts() {
    set +e
    for m in /tmp/secilc_root/dev /tmp/secilc_root/odm /tmp/secilc_root/vendor /tmp/secilc_root/product /tmp/secilc_root/system_ext /tmp/secilc_root/system /tmp/secilc_root/apex/com.android.runtime; do
        mountpoint -q "$m" && umount "$m"
    done
    for p in system system_ext product $MY_MOUNTS; do
        mountpoint -q "/mnt/donor_$p" && umount "/mnt/donor_$p"
    done
    for p in vendor odm vendor_dlkm product; do
        mountpoint -q "/mnt/base_$p" && umount "/mnt/base_$p"
    done
}
trap cleanup_mounts EXIT

for p in system system_ext product $MY_MOUNTS; do
    mkdir -p "/mnt/donor_$p"
    mount -t erofs -o ro,loop "$DONOR_IMG/${p}.img" "/mnt/donor_$p"
done
for p in vendor odm vendor_dlkm product; do
    mkdir -p "/mnt/base_$p"
    mount -t erofs -o ro,loop "$BASE_IMG/${p}.img" "/mnt/base_$p"
done

echo "=== [2/10] Copy donor partitions (folding my_* into system/my_*) + vili vendor ==="
cp -a --preserve=all /mnt/donor_system/. "$TREE/system/"
cp -a --preserve=all /mnt/donor_system_ext/. "$TREE/system_ext/"
cp -a --preserve=all /mnt/donor_product/. "$TREE/product/"
cp -a --preserve=all /mnt/base_vendor/. "$TREE/vendor/"
cp -a --preserve=all /mnt/base_odm/. "$TREE/odm/"

# Verify security.capability xattrs were preserved 1:1 on vendor
ORIG_CAPS=$(getfattr -R -h -d -m security.capability /mnt/base_vendor 2>/dev/null | grep -c "^security.capability=" || true)
COPY_CAPS=$(getfattr -R -h -d -m security.capability "$TREE/vendor" 2>/dev/null | grep -c "^security.capability=" || true)
echo "  vendor security.capability count: orig=$ORIG_CAPS copy=$COPY_CAPS"
[ "$ORIG_CAPS" = "$COPY_CAPS" ] || { echo "ERROR: security.capability count mismatch!"; exit 1; }

for m in $MY_MOUNTS; do
    [ -d "$TREE/system/$m" ] || { echo "ERROR: Missing mountpoint $TREE/system/$m"; exit 1; }
    cp -a --preserve=all "/mnt/donor_${m}/." "$TREE/system/$m/"
    echo "  folded $m -> system/$m"
done

# Helper: edit file in-place preserving inode & security.selinux
label_as() {
    local p="$1" t="$2"
    setfattr -h -n security.selinux -v "u:object_r:${t}:s0" "$p"
}

echo "=== [3/10] Harvest vili Aperture camera, Play Store, and debloat donor ==="
# 3a. Harvest Aperture + ApertureOverlayVili from vili base product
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

# 3b. Preinstall SukiSU Nova Manager & Play Store (Phonesky) via ColorOS del-app (auto-installed into /data/app)
mkdir -p "$TREE/system/my_stock/del-app/SukiSU"
cp "$BASE_IMG/SukiSU_Nova.apk" "$TREE/system/my_stock/del-app/SukiSU/SukiSU.apk"
chown 0:0 "$TREE/system/my_stock/del-app/SukiSU" "$TREE/system/my_stock/del-app/SukiSU/SukiSU.apk"
chmod 755 "$TREE/system/my_stock/del-app/SukiSU"
chmod 644 "$TREE/system/my_stock/del-app/SukiSU/SukiSU.apk"
label_as "$TREE/system/my_stock/del-app/SukiSU" system_file
label_as "$TREE/system/my_stock/del-app/SukiSU/SukiSU.apk" system_file
echo "  + preloaded my_stock/del-app/SukiSU/SukiSU.apk"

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

# 3c. Remove crashing OPPO Camera, OnePlus OTA updaters, and heavy bloatware (KEEP ColorfulEngine & FindMyPhone!)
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
    "$TREE/system/my_stock/app/RomUpdate" \
    "$TREE/system/my_stock/priv-app/KeKeMarket" \
    "$TREE/system/my_stock/app/KeKePay" \
    "$TREE/system/my_stock/priv-app/KeKeUserCenter" \
    "$TREE/system/my_stock/app/Instant" \
    "$TREE/system/my_stock/app/CardService" \
    "$TREE/system/my_region/priv-app/NOTIFICATION"; do
    if [ -e "$rm_dir" ]; then
        rm -rf "$rm_dir"
        echo "  - removed ${rm_dir#$TREE/}"
    fi
done

for app in \
    AIPaper BackupAndRestore BrowserVideo FamilyGuard FinShellWallet Gamecenter \
    Health KeKeUserCenterMember Melody OPBreathMode OPCommunity OPPOStore \
    OcrScanner OplusDocumentsReader OplusEmail OplusQuickGame OppoTranslation \
    PhoneManagerLite RiderMode Shortcuts; do
    if [ -e "$TREE/system/my_stock/del-app/$app" ]; then
        rm -rf "$TREE/system/my_stock/del-app/$app"
        echo "  - removed my_stock/del-app/$app"
    fi
done
rm -rf "$TREE/system/my_product/del-app/"*

# Guard: ColorfulEngine & FindMyPhone MUST remain so theme apply & setup wizard don't crash!
find "$TREE/system" -iname "*ColorfulEngine*" | grep -q . || echo "  NOTE: ColorfulEngine not found by name"
find "$TREE/system" -iname "*FindMyPhone*" | grep -q . || echo "  NOTE: FindMyPhone not found by name"

# 3d. Remove OnePlus 13 hardware-specific display/cutout/SystemUI overlays
rm -f "$TREE"/product/overlay/*23821* "$TREE"/product/overlay/*23893* \
      "$TREE"/system/my_product/overlay/*display*23821* "$TREE"/system/my_product/overlay/*display*23893* \
      "$TREE"/system_ext/overlay/*SystemUIResOverlay*238* || true

# 3e. Disable OPPO readdump (SIGSEGV on non-OPPO devices)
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
p.write_text("".join(out), encoding="utf-8")
PY
    echo "  ~ disabled service readdump in init.oplus.debug.rc"
fi

# 3f. Enable CN GMS by default on clean boot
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
else:
    print("  NOTE: <switch value=\"disable\" /> not found in sys_gms_download_app_whitelist.xml")
PY
fi

# 3g. Strip absent OPPO VINTF HAL declarations so native waitForService never blocks forever
VINTF_XML="$TREE/system/system/etc/vintf/manifest.xml"
if [ -f "$VINTF_XML" ]; then
    python3 - "$VINTF_XML" <<'PY'
import sys, pathlib, re
p = pathlib.Path(sys.argv[1])
s = p.read_text(encoding="utf-8", errors="ignore")
for hal in ("vendor.oplus.hardware.hummingbird", "vendor.oplus.hardware.oplusSensor", "vendor.oplus.hardware.urcc"):
    pat = re.compile(r'\s*<hal\s+format="aidl">\s*<name>' + re.escape(hal) + r'</name>.*?</hal>', re.S)
    s, n = pat.subn("", s)
    if n:
        print(f"  ~ stripped VINTF HAL declaration: {hal} ({n})")
with open(p, "r+", encoding="utf-8") as f:
    f.write(s); f.truncate()
PY
fi

echo "=== [4/10] Patch vendor HALs, framework jars, SurfaceFlinger, and QSPM libs ==="
python3 "$REPO/tools/patch_vili_vendor_hals.py" "$TREE/vendor"

python3 "$REPO/tools/patch_oplus_services.py" "$TREE/system/system/framework/oplus-services.jar"
rm -f "$TREE/system/system/framework/oat/"*/oplus-services.* "$TREE/system/system/framework/oplus-services.jar.fsv_meta"

python3 "$REPO/tools/patch_services_soundtrigger.py" "$TREE/system/system/framework/services.jar"
rm -f "$TREE/system/system/framework/oat/"*/services.* "$TREE/system/system/framework/services.jar.fsv_meta"

SF="$TREE/system/system/bin/surfaceflinger"
python3 -I "$REPO/tools/patch_sf_waits.py" "$SF" /tmp/sf.new
cat /tmp/sf.new > "$SF"
rm -f /tmp/sf.new "${SF}.fsv_meta"

for qlib in libupdateprof.qti.so libtrigger-handler.so; do
    F="$TREE/system_ext/lib64/$qlib"
    if [ -f "$F" ]; then
        python3 "$REPO/tools/patch_qspm_waits.py" "$F"
        rm -f "${F}.fsv_meta"
    fi
done

echo "=== [5/10] Build & install ViliFrameworkOverlay.apk + zz_vili_port.rc ==="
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

# Auto-detect exact Xiaomi SM8350 audio_policy_configuration.xml path inside vili vendor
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
if [ -z "$AUDIO_POLICY" ]; then
    echo "ERROR: Could not find audio_policy_configuration.xml in vili vendor!"
    find "$TREE/vendor/etc" -name "*audio_policy*"
    exit 1
fi
echo "  Detected vili audio policy: $AUDIO_POLICY"

sed "s|__AUDIO_POLICY_PATH__|$AUDIO_POLICY|g" "$REPO/init/zz_vili_port.rc" > "$TREE/product/etc/init/zz_vili_port.rc"
chown 0:0 "$TREE/product/etc/init/zz_vili_port.rc"
chmod 644 "$TREE/product/etc/init/zz_vili_port.rc"
label_as "$TREE/product/etc/init/zz_vili_port.rc" system_file

echo "=== [6/10] Patch build.prop identity, centered cutout, 120Hz, and feature XMLs ==="
MMBP="$TREE/system/my_manifest/build.prop"
python3 - "$MMBP" <<'PY'
import sys, pathlib
p = pathlib.Path(sys.argv[1])
lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()
drop = (
    "ro.product.first_api_level=",
    "ro.product.vendor.",
    "ro.product.odm.",
    "ro.product.bootimage.",
    "ro.product.device=",
    "ro.product.name=",
    "ro.product.model=",
    "ro.product.manufacturer=",
)
out = [l for l in lines if not l.startswith(drop)]
out += [
    "# vili ColorOS 17 port overrides",
    "ro.product.device=vili",
    "ro.product.name=vili",
    "ro.product.model=2107113SG",
    "ro.product.marketname=Xiaomi 11T Pro",
    "ro.product.manufacturer=Xiaomi",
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
    "ro.oplus.display.screenhole.positon": "513,0:567,110",
    "ro.oplus.display.screen.heteromorphism": "513,0:567,110",
    "persist.sys.block.fingerprint": "false",
    "ro.oplus.display.vrr": "0",
    "ro.oplus.display.ltpo": "0",
    "ro.vendor.display.adfr": "0",
}
seen = set()
out = []
for l in lines:
    k = l.split("=", 1)[0] if "=" in l else ""
    if k in set_kv:
        out.append(f"{k}={set_kv[k]}")
        seen.add(k)
    elif k.startswith(("ro.oplus.display.vrr.", "ro.oplus.display.resolution.")):
        continue
    else:
        out.append(l)
for k, v in set_kv.items():
    if k not in seen:
        out.append(f"{k}={v}")
with open(p, "r+", encoding="utf-8") as f:
    f.write("\n".join(out) + "\n"); f.truncate()
PY

# Patch my_product feature XMLs: switch optical UDFPS -> side capacitive FPS, drop voice_wakeup SVA, add AOSP signal bars
python3 - "$TREE/system" <<'PY'
import glob, re, sys
root = sys.argv[1]
disable_sub = (
    "fingerprint.optical",
    "fingerprint.udfps",
    "audio.voice_wakeup_",
    "speechassist.oneshot.support",
)
for fpath in glob.glob(root + "/my_*/etc/**/*.xml", recursive=True):
    try:
        s = open(fpath, encoding="utf-8").read()
    except (UnicodeDecodeError, IsADirectoryError, FileNotFoundError):
        continue
    if "oplus-feature" not in s and "feature" not in s:
        continue
    def repl(m):
        nm = m.group(1)
        if any(sub in nm for sub in disable_sub):
            return f"<!-- vili-port off: {nm} -->"
        return m.group(0)
    t = re.sub(r'<(?:oplus-)?feature\s+name="([^"]+)"[^>]*/?>', repl, s)
    if t != s:
        with open(fpath, "r+", encoding="utf-8") as h:
            h.write(t); h.truncate()
        print("  trimmed features in", fpath)

feat_xml = root + "/my_product/etc/permissions/oplus.feature.android.xml"
try:
    s = open(feat_xml, encoding="utf-8").read()
    add_feats = [
        "oplus.software.side_fingerprint",
        "oplus.software.radio.jp_signal_strength",
        "oplus.software.radio.signal_smooth_disabled",
    ]
    ins = ""
    for fn in add_feats:
        if fn not in s:
            ins += f'    <oplus-feature name="{fn}" /> <!-- vili-port -->\n'
    if ins:
        idx = s.rstrip().rfind("</")
        s = s[:idx] + ins + s[idx:]
        with open(feat_xml, "r+", encoding="utf-8") as h:
            h.write(s); h.truncate()
        print("  added side-FPS & signal features to oplus.feature.android.xml")
except FileNotFoundError:
    print("  NOTE: oplus.feature.android.xml not found")
PY

# Enable ADB on first boot for safe bring-up diagnostics (ro.adb.secure=1 kept for security? No, keep mtp,adb convenient)
PBP="$TREE/product/etc/build.prop"
python3 - "$PBP" <<'PY'
import sys, pathlib
p = pathlib.Path(sys.argv[1])
lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()
lines = [l for l in lines if not l.startswith(("persist.sys.usb.config=", "persist.service.adb.enable=", "persist.sys.adb.enable="))]
lines += [
    "# vili ColorOS 17 port defaults",
    "persist.sys.usb.config=mtp,adb",
    "persist.service.adb.enable=1",
    "persist.sys.adb.enable=1",
]
with open(p, "r+", encoding="utf-8") as f:
    f.write("\n".join(lines) + "\n"); f.truncate()
PY

echo "=== [7/10] Reconcile property_contexts, genfscon, and SELinux CIL ==="
for tgt in \
    "$TREE/system/system/etc/selinux/plat_property_contexts" \
    "$TREE/system_ext/etc/selinux/system_ext_property_contexts" \
    "$TREE/product/etc/selinux/product_property_contexts"; do
    if [ -f "$tgt" ]; then
        OLD_CTX=$(getfattr -h -n security.selinux --only-values "$tgt" 2>/dev/null | tr -d '\0' || true)
        python3 "$REPO/tools/propctx_check.py" --drop "$tgt" \
            "$TREE/vendor/etc/selinux/vendor_property_contexts" \
            "$TREE/odm/etc/selinux/odm_property_contexts"
        [ -n "$OLD_CTX" ] && setfattr -h -n security.selinux -v "$OLD_CTX" "$tgt"
    fi
done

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
    cat /tmp/genfs.new > "$g"
    rm -f /tmp/genfs.new
    after=$(grep -c "^(genfscon" "$g" || true)
    echo "  $(basename "$g"): $before -> $after genfscon rules"
done

# Dynamically filter & append vili SELinux CIL rules against merged declared types
VER=$(tr -d '\r\n' < "$TREE/vendor/etc/selinux/plat_sepolicy_vers.txt")
echo "  vili vendor plat_sepolicy_vers = $VER"
# Append /dev/ion (ion_device) & /dev/socket/oplus_dnsproxyd (dnsproxyd_socket) in-place to product_file_contexts
PROD_FC="$TREE/product/etc/selinux/product_file_contexts"
if [ -f "$PROD_FC" ] && [ -f "$REPO/sepolicy/vili_product_file_contexts" ]; then
    python3 - "$PROD_FC" "$REPO/sepolicy/vili_product_file_contexts" <<'PY'
import sys, pathlib
fc = pathlib.Path(sys.argv[1])
extra = [l.strip() for l in pathlib.Path(sys.argv[2]).read_text(encoding="utf-8").splitlines() if l.strip()]
cur = fc.read_text(encoding="utf-8", errors="ignore")
lines = cur.splitlines()
added = []
for e in extra:
    key = e.split()[0]
    if not any(l.strip().startswith(key + " ") or l.strip().startswith(key + "\t") for l in lines):
        lines.append(e)
        added.append(e)
if added:
    with open(fc, "r+", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
        f.truncate()
    print(f"  + appended {len(added)} entries to product_file_contexts: {added}")
else:
    print("  product_file_contexts already contains vili entries")
PY
else
    echo "ERROR: Missing product_file_contexts ($PROD_FC) or vili_product_file_contexts!"
    exit 1
fi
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
python3 "$REPO/tools/filter_cil_rules.py" "$REPO/sepolicy/vili_sepolicy.cil" /tmp/vili_filtered.cil "${CIL_REFS[@]}"
cat /tmp/vili_filtered.cil >> "$TREE/product/etc/selinux/product_sepolicy.cil"
rm -f /tmp/vili_filtered.cil

echo "=== [8/10] Run offline verification & ColorOS 17 ARM64 secilc policy compile ==="
python3 "$REPO/tools/verify_rom_offline.py" "$TREE" "$REPO"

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
# Compile at policyvers 31 (Linux 5.4), 32, and 33 inside chroot using ColorOS 17's own ARM64 secilc
for pver in 31 32 33; do
    RUN_ARGS=()
    skip_next=0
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

echo "=== [9/10] Check space & pack EROFS images (-zlz4hc -C65536 -T0) ==="
echo "  Raw directory breakdown under system/:"
du -sh "$TREE/system/"* 2>/dev/null | sort -hr | head -n 15

for part in system system_ext product vendor; do
    echo "  Packing ${part}.img ..."
    mkfs.erofs -zlz4hc -C65536 -T0 "$OUT/${part}.img" "$TREE/$part" >"/tmp/mkfs_${part}.log" 2>&1
    fsck.erofs "$OUT/${part}.img"
    echo "  [PASS] fsck.erofs ${part}.img: $(stat -c%s "$OUT/${part}.img") bytes"
done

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

if [ "$TOTAL" -gt "$MAX_LOGICAL_TOTAL" ]; then
    echo "ERROR: Total EROFS size ($TOTAL) exceeds vili super limit ($MAX_LOGICAL_TOTAL)!"
    echo "Top 25 largest dirs inside system/my_*:"
    du -sm "$TREE/system/my_"*/* "$TREE/system/my_"*/*/* 2>/dev/null | sort -nr | head -n 25
    exit 1
fi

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
d = open(sys.argv[1], "rb").read(4)
magic = struct.unpack("<I", d)[0]
assert magic == 0xED26FF3A, f"Bad sparse magic: {magic:#x}"
print(f"  [PASS] super.img sparse magic verified: {magic:#x}")
PY
echo "=== BUILD_ROM.SH COMPLETE ==="
