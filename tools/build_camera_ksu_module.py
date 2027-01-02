#!/usr/bin/env python3
"""Package HyperOS 3 Leica Camera v6.7 into a reversible SukiSU/KernelSU live test module ZIP.

Uses the exact outputs produced by tools/fetch_patch_miuicamera.py and camera/configs/
without modifying super.img or removing Aperture.
"""
from __future__ import annotations

import argparse
import hashlib
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_patch_miuicamera as fpm  # noqa: E402

MODULE_PROP = """\
id=vili_leica_cam_test
name=Xiaomi 11T Pro (vili) Leica Camera v6.7 Test
version=v6.7.0002800-vili-test1
versionCode=670002801
author=vili-coloros17-port
description=Reversible SukiSU/KernelSU live test module for HyperOS 3 Leica Camera v6.7 on ColorOS 17 (keeps Aperture intact).
"""

UPDATE_BINARY = """\
#!/sbin/sh
OUTFD=$2
ZIPFILE=$3
ui_print() { echo -e "ui_print $1\\nui_print" >> "/proc/self/fd/$OUTFD"; }
ui_print "Use SukiSU / KernelSU manager (ksud module install) to install this module."
exit 1
"""

UPDATER_SCRIPT = "#MAGISK\n"

CUSTOMIZE_SH = """\
#!/system/bin/sh
DEV_VENDOR="$(getprop ro.product.vendor.device)"
DEV_SYS="$(getprop ro.product.device)"
if [ "$DEV_VENDOR" != "vili" ] && [ "$DEV_SYS" != "vili" ]; then
    abort "! This test module is strictly for Xiaomi 11T Pro (vili), got vendor=$DEV_VENDOR system=$DEV_SYS"
fi

# post-fs-data.sh owns standalone OverlayFS mounting (works without a KSU 3.0 metamodule).
touch "$MODPATH/skip_mount"
touch "$MODPATH/skip_mountify"

set_perm_recursive "$MODPATH" 0 0 0755 0644
set_perm "$MODPATH/post-fs-data.sh" 0 0 0755
set_perm "$MODPATH/global_mount.sh" 0 0 0755
ui_print "- Installed vili Leica Camera v6.7 test module (Aperture kept intact)"
"""

SYSTEM_PROP = """\
persist.vendor.camera.privapp.list=com.oneplus.camera,com.oppo.camera,com.oplus.engineercamera,com.oplus.camera,com.android.camera
persist.camera.privapp.list=com.oneplus.camera,com.oppo.camera,com.oplus.engineercamera,com.oplus.camera,com.android.camera
vendor.camera.aux.packagelist=com.snapchat.android,org.lineageos.aperture,org.lineageos.aperture.dev,com.android.camera
ro.com.google.lens.oem_camera_package=com.android.camera
ro.miui.notch=1
ro.product.mod_device=vili_global
ro.miui.ui.version.code=816
ro.miui.ui.version.name=V816
"""

SEPOLICY_RULE = """\
# Live SukiSU/KernelSU SELinux rules for HyperOS 3 Leica Camera v6.7 test module on vili ColorOS 17
allow priv_app vendor_hal_camerapostproc_xiaomi_hwservice hwservice_manager { find }
allow priv_app_34 vendor_hal_camerapostproc_xiaomi_hwservice hwservice_manager { find }
allow priv_app_35 vendor_hal_camerapostproc_xiaomi_hwservice hwservice_manager { find }
allow priv_app_36 vendor_hal_camerapostproc_xiaomi_hwservice hwservice_manager { find }
allow priv_app_37 vendor_hal_camerapostproc_xiaomi_hwservice hwservice_manager { find }
allow platform_app vendor_hal_camerapostproc_xiaomi_hwservice hwservice_manager { find }
allow platform_app_36 vendor_hal_camerapostproc_xiaomi_hwservice hwservice_manager { find }

allow priv_app hal_camera_default binder { call transfer }
allow hal_camera_default priv_app binder { call transfer }
allow priv_app hal_camera_default fd { use }
allow hal_camera_default priv_app fd { use }

allow priv_app_34 hal_camera_default binder { call transfer }
allow hal_camera_default priv_app_34 binder { call transfer }
allow priv_app_34 hal_camera_default fd { use }
allow hal_camera_default priv_app_34 fd { use }

allow priv_app_35 hal_camera_default binder { call transfer }
allow hal_camera_default priv_app_35 binder { call transfer }
allow priv_app_35 hal_camera_default fd { use }
allow hal_camera_default priv_app_35 fd { use }

allow priv_app_36 hal_camera_default binder { call transfer }
allow hal_camera_default priv_app_36 binder { call transfer }
allow priv_app_36 hal_camera_default fd { use }
allow hal_camera_default priv_app_36 fd { use }

allow priv_app_37 hal_camera_default binder { call transfer }
allow hal_camera_default priv_app_37 binder { call transfer }
allow priv_app_37 hal_camera_default fd { use }
allow hal_camera_default priv_app_37 fd { use }

allow platform_app hal_camera_default binder { call transfer }
allow hal_camera_default platform_app binder { call transfer }
allow platform_app hal_camera_default fd { use }
allow hal_camera_default platform_app fd { use }

allow platform_app_36 hal_camera_default binder { call transfer }
allow hal_camera_default platform_app_36 binder { call transfer }
allow platform_app_36 hal_camera_default fd { use }
allow hal_camera_default platform_app_36 fd { use }

allow priv_app vendor_camera_prop file { getattr map open read }
allow priv_app_34 vendor_camera_prop file { getattr map open read }
allow priv_app_35 vendor_camera_prop file { getattr map open read }
allow priv_app_36 vendor_camera_prop file { getattr map open read }
allow priv_app_37 vendor_camera_prop file { getattr map open read }
allow platform_app vendor_camera_prop file { getattr map open read }
allow platform_app_36 vendor_camera_prop file { getattr map open read }

allow priv_app vendor_camera_data_file dir { append map open read write search add_name remove_name getattr }
allow priv_app_34 vendor_camera_data_file dir { append map open read write search add_name remove_name getattr }
allow priv_app_35 vendor_camera_data_file dir { append map open read write search add_name remove_name getattr }
allow priv_app_36 vendor_camera_data_file dir { append map open read write search add_name remove_name getattr }
allow priv_app_37 vendor_camera_data_file dir { append map open read write search add_name remove_name getattr }
allow platform_app vendor_camera_data_file dir { append map open read write search add_name remove_name getattr }
allow platform_app_36 vendor_camera_data_file dir { append map open read write search add_name remove_name getattr }

allow priv_app vendor_camera_data_file file { getattr open read write create setattr unlink }
allow priv_app_34 vendor_camera_data_file file { getattr open read write create setattr unlink }
allow priv_app_35 vendor_camera_data_file file { getattr open read write create setattr unlink }
allow priv_app_36 vendor_camera_data_file file { getattr open read write create setattr unlink }
allow priv_app_37 vendor_camera_data_file file { getattr open read write create setattr unlink }
allow platform_app vendor_camera_data_file file { getattr open read write create setattr unlink }
allow platform_app_36 vendor_camera_data_file file { getattr open read write create setattr unlink }

allow priv_app adsprpcd_file dir { open read search }
allow priv_app_34 adsprpcd_file dir { open read search }
allow priv_app_35 adsprpcd_file dir { open read search }
allow priv_app_36 adsprpcd_file dir { open read search }
allow priv_app_37 adsprpcd_file dir { open read search }
allow platform_app adsprpcd_file dir { open read search }
allow platform_app_36 adsprpcd_file dir { open read search }

allow priv_app vendor_xdsp_device chr_file { ioctl open read write getattr }
allow priv_app_34 vendor_xdsp_device chr_file { ioctl open read write getattr }
allow priv_app_35 vendor_xdsp_device chr_file { ioctl open read write getattr }
allow priv_app_36 vendor_xdsp_device chr_file { ioctl open read write getattr }
allow priv_app_37 vendor_xdsp_device chr_file { ioctl open read write getattr }
allow platform_app vendor_xdsp_device chr_file { ioctl open read write getattr }
allow platform_app_36 vendor_xdsp_device chr_file { ioctl open read write getattr }

allow priv_app vendor_qdsp_device chr_file { ioctl open read write getattr }
allow priv_app_34 vendor_qdsp_device chr_file { ioctl open read write getattr }
allow priv_app_35 vendor_qdsp_device chr_file { ioctl open read write getattr }
allow priv_app_36 vendor_qdsp_device chr_file { ioctl open read write getattr }
allow priv_app_37 vendor_qdsp_device chr_file { ioctl open read write getattr }
allow platform_app vendor_qdsp_device chr_file { ioctl open read write getattr }
allow platform_app_36 vendor_qdsp_device chr_file { ioctl open read write getattr }

# KSU TEST-ONLY (NEVER add to ROM CIL): Fix 8 read-only EROFS /vendor still labels libmialgoengine.so as vendor_file.
allow priv_app vendor_file file { getattr map open read execute }
allow priv_app_34 vendor_file file { getattr map open read execute }
allow priv_app_35 vendor_file file { getattr map open read execute }
allow priv_app_36 vendor_file file { getattr map open read execute }
allow priv_app_37 vendor_file file { getattr map open read execute }
allow platform_app vendor_file file { getattr map open read execute }
allow platform_app_36 vendor_file file { getattr map open read execute }
"""

POST_FS_DATA_SH = """\
#!/system/bin/sh
MODDIR="${0%/*}"
PATH=/data/adb/ksu/bin:/data/adb/magisk:$PATH

touch "$MODDIR/skip_mount" 2>/dev/null
touch "$MODDIR/skip_mountify" 2>/dev/null

# Ensure persisted camera allowlists always include com.android.camera for this live test.
RESETPROP=/data/adb/ksu/bin/resetprop
if [ -x "$RESETPROP" ]; then
    "$RESETPROP" -n persist.vendor.camera.privapp.list "com.oneplus.camera,com.oppo.camera,com.oplus.engineercamera,com.oplus.camera,com.android.camera"
    "$RESETPROP" -n persist.camera.privapp.list "com.oneplus.camera,com.oppo.camera,com.oplus.engineercamera,com.oplus.camera,com.android.camera"
fi

if [ -f "$MODDIR/global_mount.sh" ]; then
    sh "$MODDIR/global_mount.sh"
fi
"""

GLOBAL_MOUNT_SH = """\
#!/system/bin/sh
# Standalone OverlayFS mount for vili Leica Camera v6.7 live test (no KSU metamodule required).
# Intentionally does NOT call `ksud kernel umount add` so non-root com.android.camera sees the overlays.
PATH=/data/adb/ksu/bin:/data/adb/magisk:/system/bin:$PATH
MODDIR="${0%/*}"

LOG() {
    echo "vili_leica_cam: $*" >> /dev/kmsg
}

set_ctx() {
    local ctx="$1"
    local target="$2"
    chcon -R "$ctx" "$target" 2>/dev/null || busybox chcon -R "$ctx" "$target" 2>/dev/null
}

touch "$MODDIR/skip_mount" 2>/dev/null
touch "$MODDIR/skip_mountify" 2>/dev/null

MNT_BASE=""
for cand in /mnt /data/local/tmp /mnt/vendor /dev; do
    if [ -w "$cand" ]; then
        MNT_BASE="$cand"
        break
    fi
done
if [ -z "$MNT_BASE" ]; then
    LOG "no writable staging directory found"
    exit 1
fi

STAGING="$MNT_BASE/vili_leica_cam_mnt"
SPARSE_IMG="$MNT_BASE/vili_leica_cam_mnt.img"

busybox umount -l "$STAGING" 2>/dev/null || umount -l "$STAGING" 2>/dev/null
rm -rf "$STAGING" "$SPARSE_IMG" 2>/dev/null
mkdir -p "$STAGING"

check_tmpfs_xattr() {
    local test_dir="$MNT_BASE/.vili_cam_xattr_$$"
    mkdir -p "$test_dir"
    if busybox mount -t tmpfs tmpfs "$test_dir" 2>/dev/null || mount -t tmpfs tmpfs "$test_dir" 2>/dev/null; then
        touch "$test_dir/.t"
        if busybox setfattr -n trusted.overlay.whiteout -v y "$test_dir/.t" 2>/dev/null || setfattr -n trusted.overlay.whiteout -v y "$test_dir/.t" 2>/dev/null; then
            busybox umount -l "$test_dir" 2>/dev/null || umount -l "$test_dir" 2>/dev/null
            rm -rf "$test_dir"
            return 0
        fi
        busybox umount -l "$test_dir" 2>/dev/null || umount -l "$test_dir" 2>/dev/null
    fi
    rm -rf "$test_dir"
    return 1
}

USED_EXT4=0
if check_tmpfs_xattr; then
    LOG "using tmpfs staging at $STAGING"
    busybox mount -t tmpfs tmpfs "$STAGING" || mount -t tmpfs tmpfs "$STAGING"
else
    LOG "using 384 MiB ext4 sparse fallback at $SPARSE_IMG"
    USED_EXT4=1
    busybox dd if=/dev/zero of="$SPARSE_IMG" bs=1M count=0 seek=384 2>/dev/null
    /system/bin/mkfs.ext4 -O ^has_journal -m 0 "$SPARSE_IMG" >/dev/null 2>&1
    chcon "u:object_r:ksu_file:s0" "$SPARSE_IMG" 2>/dev/null || true
    busybox mount -o loop,rw,noatime,nodiratime "$SPARSE_IMG" "$STAGING" || mount -o loop,rw,noatime,nodiratime "$SPARSE_IMG" "$STAGING"
fi

if [ ! -d "$STAGING" ]; then
    LOG "failed to prepare staging directory"
    exit 1
fi

mount_overlay_dir() {
    local src="$1"
    local stage_name="$2"
    local target="$3"
    local ctx="$4"
    local fallback_ctx="$5"
    [ -d "$src" ] || return 0
    [ -d "$target" ] || return 0
    local dst="$STAGING/$stage_name"
    mkdir -p "$dst"
    cp -Lrf "$src"/. "$dst/"
    find "$dst" -type d -exec chmod 0755 {} +
    find "$dst" -type f -exec chmod 0644 {} +
    chown -R 0:0 "$dst" 2>/dev/null || true
    if ! set_ctx "$ctx" "$dst" && [ -n "$fallback_ctx" ]; then
        set_ctx "$fallback_ctx" "$dst" || true
    fi
    if busybox mount -t overlay -o "ro,lowerdir=$dst:$target" overlay "$target" 2>/dev/null || mount -t overlay -o "ro,lowerdir=$dst:$target" overlay "$target" 2>/dev/null; then
        LOG "mounted overlay $stage_name -> $target (ctx=$ctx)"
    else
        LOG "ERROR: failed to mount overlay $stage_name -> $target"
    fi
}

mount_overlay_dir "$MODDIR/system/priv-app" "system_priv_app" "/system/priv-app" "u:object_r:system_file:s0" ""
mount_overlay_dir "$MODDIR/system/lib64"    "system_lib64"    "/system/lib64"    "u:object_r:system_lib_file:s0" "u:object_r:system_file:s0"
mount_overlay_dir "$MODDIR/system/etc"      "system_etc"      "/system/etc"      "u:object_r:system_file:s0" ""
mount_overlay_dir "$MODDIR/vendor_etc"      "vendor_etc"      "/vendor/etc"      "u:object_r:vendor_configs_file:s0" "u:object_r:vendor_file:s0"

busybox umount -l "$STAGING" 2>/dev/null || umount -l "$STAGING" 2>/dev/null
if [ "$USED_EXT4" -eq 1 ]; then
    rm -f "$SPARSE_IMG" 2>/dev/null || true
fi
LOG "standalone mount complete"
exit 0
"""


def write_text_entry(zout: zipfile.ZipFile, arcname: str, text: str, mode: int = 0o644) -> None:
    if "\r" in text:
        raise ValueError(f"CRLF detected in {arcname}")
    zi = zipfile.ZipInfo(arcname)
    zi.compress_type = zipfile.ZIP_DEFLATED
    zi.create_system = 3  # Unix
    zi.external_attr = (0o100000 | mode) << 16
    zout.writestr(zi, text.encode("utf-8"))


def write_file_entry(
    zout: zipfile.ZipFile,
    arcname: str,
    src: Path,
    compress_type: int = zipfile.ZIP_DEFLATED,
    mode: int = 0o644,
) -> None:
    if not src.is_file():
        raise FileNotFoundError(f"Missing required input: {src}")
    zi = zipfile.ZipInfo(arcname)
    zi.compress_type = compress_type
    zi.create_system = 3
    zi.external_attr = (0o100000 | mode) << 16
    zout.writestr(zi, src.read_bytes())


def build_module_zip(repo_root: Path, cam_out: Path, output_zip: Path) -> None:
    cam_apk = cam_out / "system" / "priv-app" / "MiuiCamera" / "MiuiCamera.apk"
    fpm.verify_patched_apk(cam_apk, verify_sig=True)

    output_zip.parent.mkdir(parents=True, exist_ok=True)
    tmp_zip = output_zip.with_suffix(".zip.tmp")
    tmp_zip.unlink(missing_ok=True)

    required_libs = (*fpm.XIAOMI_LIBS.keys(), fpm.SHIM_NAME)
    cfg_map = (
        ("public.libraries-xiaomi.txt", "system/etc/public.libraries-xiaomi.txt"),
        ("privapp-permissions-miuicamera.xml", "system/etc/permissions/privapp-permissions-miuicamera.xml"),
        ("default-permissions-miuicamera.xml", "system/etc/default-permissions/default-permissions-miuicamera.xml"),
        ("miuicamera-hiddenapi-package-whitelist.xml", "system/etc/sysconfig/miuicamera-hiddenapi-package-whitelist.xml"),
    )

    with zipfile.ZipFile(tmp_zip, "w") as zout:
        write_text_entry(zout, "module.prop", MODULE_PROP, 0o644)
        write_text_entry(zout, "META-INF/com/google/android/update-binary", UPDATE_BINARY, 0o755)
        write_text_entry(zout, "META-INF/com/google/android/updater-script", UPDATER_SCRIPT, 0o644)
        write_text_entry(zout, "customize.sh", CUSTOMIZE_SH, 0o755)
        write_text_entry(zout, "system.prop", SYSTEM_PROP, 0o644)
        write_text_entry(zout, "sepolicy.rule", SEPOLICY_RULE, 0o644)
        write_text_entry(zout, "post-fs-data.sh", POST_FS_DATA_SH, 0o755)
        write_text_entry(zout, "global_mount.sh", GLOBAL_MOUNT_SH, 0o755)

        write_file_entry(zout, "system/priv-app/MiuiCamera/MiuiCamera.apk", cam_apk, compress_type=zipfile.ZIP_STORED)

        for lib in required_libs:
            lp = cam_out / "system" / "lib64" / lib
            if lib == fpm.SHIM_NAME:
                fpm.verify_elf64_shim(lp)
            else:
                fpm.verify_xiaomi_so(lp, lib)
            write_file_entry(zout, f"system/lib64/{lib}", lp, compress_type=zipfile.ZIP_DEFLATED)

        for src_name, dst_arc in cfg_map:
            cfg = repo_root / "camera" / "configs" / src_name
            write_text_entry(zout, dst_arc, cfg.read_text(encoding="utf-8"), 0o644)

        for png in fpm.LUT_PNGS:
            pp = cam_out / "vendor" / "etc" / png
            write_file_entry(zout, f"vendor_etc/{png}", pp, compress_type=zipfile.ZIP_STORED)

    # Verify ZIP integrity and required entries
    with zipfile.ZipFile(tmp_zip, "r") as zin:
        bad = zin.testzip()
        if bad is not None:
            raise ValueError(f"Corrupt ZIP member: {bad}")
        names = set(zin.namelist())
        expected = {
            "module.prop",
            "customize.sh",
            "system.prop",
            "sepolicy.rule",
            "post-fs-data.sh",
            "global_mount.sh",
            "system/priv-app/MiuiCamera/MiuiCamera.apk",
            *(f"system/lib64/{lib}" for lib in required_libs),
            *(dst for _, dst in cfg_map),
            *(f"vendor_etc/{png}" for png in fpm.LUT_PNGS),
        }
        missing = sorted(expected - names)
        if missing:
            raise ValueError(f"Module ZIP missing entries: {missing}")

    tmp_zip.replace(output_zip)
    sha = hashlib.sha256(output_zip.read_bytes()).hexdigest()
    print(f"[PASS] Built {output_zip} ({output_zip.stat().st_size:,} B, SHA-256={sha})")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo-root", type=Path, required=True)
    ap.add_argument("--cam-out", type=Path, required=True)
    ap.add_argument("--output", type=Path, required=True)
    args = ap.parse_args()
    build_module_zip(args.repo_root, args.cam_out, args.output)


if __name__ == "__main__":
    main()
