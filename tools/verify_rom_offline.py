#!/usr/bin/env python3
"""Offline verification gate for Xiaomi 11T Pro (vili) ColorOS 17 ROM build.

Checks:
1. Every file/dir/symlink in system, system_ext, product, vendor has a security.selinux xattr.
2. Zero stale .odex/.vdex/.art/.fsv_meta files remain for patched jars/binaries.
3. Re-verifies composer-service, audio.primary.*.so, oplus-services.jar, services.jar,
   libupdateprof.qti.so, libtrigger-handler.so with --check.
4. Verifies property_contexts has 0 conflicts across all 5 partitions.
"""
import hashlib
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from install_delapps_dirty import KNOWN_PACKAGES, parse_apk_package_name
from prepare_orelax import verify as verify_orelax
from rom_targets import PARTITIONS, parse_targets


def check_selinux_xattrs(part_dir: Path) -> None:
    missing = []
    total = 1
    try:
        os.getxattr(str(part_dir), b"security.selinux", follow_symlinks=False)
    except OSError:
        missing.append(str(part_dir))
    for dp, dns, fns in os.walk(part_dir):
        for name in dns + fns:
            p = os.path.join(dp, name)
            total += 1
            try:
                os.getxattr(p, b"security.selinux", follow_symlinks=False)
            except OSError:
                missing.append(p)
    if missing:
        for m in missing[:20]:
            print(f"  MISSING security.selinux: {m}")
        raise SystemExit(f"FAIL: {part_dir.name} has {len(missing)}/{total} entries missing security.selinux!")
    print(f"  [PASS] {part_dir.name}: {total:,} entries, 0 missing security.selinux")


def check_no_stale_preopt(tree: Path, targets: list[str]) -> None:
    stale = []
    if "system" in targets:
        for rel in [
            "system/system/framework/oplus-services.jar.fsv_meta",
            "system/system/framework/services.jar.fsv_meta",
            "system/system/bin/surfaceflinger.fsv_meta",
        ]:
            p = tree / rel
            if p.exists():
                stale.append(str(p))
        for base in (tree / "system/system/framework/oat").glob("*"):
            for nm in ("oplus-services", "services"):
                for ext in (".odex", ".vdex", ".art"):
                    p = base / f"{nm}{ext}"
                    if p.exists():
                        stale.append(str(p))
    if "system_ext" in targets:
        for rel in [
            "system_ext/lib64/libupdateprof.qti.so.fsv_meta",
            "system_ext/lib64/libtrigger-handler.so.fsv_meta",
            "system_ext/lib64/libcsextimpl.so.fsv_meta",
            "system_ext/framework/oplus-telephony-common.jar.fsv_meta",
        ]:
            p = tree / rel
            if p.exists():
                stale.append(str(p))
        for base in (tree / "system_ext/framework/oat").glob("*"):
            for ext in (".odex", ".vdex", ".art"):
                p = base / f"oplus-telephony-common{ext}"
                if p.exists():
                    stale.append(str(p))
    if "vendor" in targets:
        # META-01: ensure no stale fs-verity sidecars exist next to patched vendor ELFs.
        for p in [
            tree / "vendor/bin/hw/vendor.qti.hardware.display.composer-service.fsv_meta",
            *(tree / "vendor/lib/hw").glob("audio.primary.*.so.fsv_meta"),
            *(tree / "vendor/lib64/hw").glob("audio.primary.*.so.fsv_meta"),
        ]:
            if p.exists():
                stale.append(str(p))
    if stale:
        for s in stale:
            print(f"  STALE preopt/fsv_meta: {s}")
        raise SystemExit("FAIL: Stale preopt/fsv_meta files found!")
    print("  [PASS] Zero stale preopt/fsv_meta files for patched targets")


def check_vili_display(repo: Path, rdump: str) -> None:
    xml = ET.parse(repo / "overlays/ViliFrameworkOverlay/res/values/config.xml")
    outer = [item.text for item in xml.findall("./array[@name='config_sfps_sensor_props']/item")]
    attrs = [item.text for item in xml.findall("./array[@name='config_sfps_sensor_props_0']/item")]
    if outer != ["@array/config_sfps_sensor_props_0"] or attrs != ["local:4630946545580055170", "1080", "915", "200"]:
        raise SystemExit("FAIL: expected nested config_sfps_sensor_props -> @array/config_sfps_sensor_props_0 with 4 vili side fingerprint properties")
    level = int(xml.findtext("./integer[@name='config_screenBrightnessDoze']", "0"))
    value = float(xml.findtext("./item[@name='config_screenBrightnessDozeFloat']", "0"))
    if level != 17 or not (222 / 8191 < value <= 1 and abs(value - (level - 1) / 254) < 1e-6):
        raise SystemExit("FAIL: doze float and integer brightness mismatch")
    for key in ("dimen/config_screenBrightnessDozeFloat", "integer/config_screenBrightnessDoze",
                "array/config_sfps_sensor_props", "array/config_sfps_sensor_props_0", attrs[0]):
        if key not in rdump:
            raise SystemExit(f"FAIL: missing compiled framework overlay resource {key}")


def check_cne_boot(tree: Path, repo: Path, rc: str) -> None:
    script = tree / "product/etc/vili_cne_network.sh"
    source = (repo / "init/vili_cne_network.sh").read_bytes()
    if script.is_symlink() or script.read_bytes() != source or b"\r" in source:
        raise SystemExit("FAIL: CNE boot script mismatch or CRLF")
    st = script.stat()
    label = os.getxattr(script, "security.selinux").rstrip(b"\0")
    if (st.st_uid, st.st_gid, st.st_mode & 0o7777, label) != (0, 0, 0o644, b"u:object_r:system_file:s0"):
        raise SystemExit("FAIL: CNE boot script ownership, mode or SELinux label")
    hook = "exec_background u:r:shell:s0 shell shell -- /system/bin/sh /product/etc/vili_cne_network.sh --apply"
    section, hooks = "", []
    for line in rc.splitlines():
        line = line.strip()
        if line.startswith(("on ", "service ")):
            section = line
        if line and not line.startswith("#") and "vili_cne_network.sh" in line:
            hooks.append((section, line))
    if hooks != [("on property:sys.boot_completed=1", hook)]:
        raise SystemExit("FAIL: missing, duplicate or misplaced CNE boot hook")
    # Also validate reused vendor.img when only product is rebuilt.
    apks = re.findall(r"^([0-9a-f]{64})  /(vendor/app/\w+/\w+\.apk)$", source.decode(), re.M)
    if len(set(path for _, path in apks)) != 3:
        raise SystemExit("FAIL: expected three pinned CNE shared UID packages")
    for digest, path in apks:
        if hashlib.sha256((tree / path).read_bytes()).hexdigest() != digest:
            raise SystemExit(f"FAIL: CNE shared UID APK mismatch: {path}")
    print("  [PASS] CNE boot hook, script and vendor APKs")


def check_radio_sepolicy_redline(cil_path: Path) -> None:
    """POL-01: forbid granting radio access to vendor_hal_factory_aidlservice or default_android_service."""
    txt = cil_path.read_text(encoding="utf-8", errors="ignore")
    bad_targets = ("vendor_hal_factory_aidlservice", "default_android_service", "default_android_hwservice")
    for lineno, raw in enumerate(txt.splitlines(), 1):
        line = raw.split(";", 1)[0].strip()
        if not re.match(r"^\(allow\s+radio\b", line):
            continue
        for bt in bad_targets:
            if re.search(r"\b" + re.escape(bt) + r"\b", line):
                raise SystemExit(f"FAIL: POL-01 redline violated at {cil_path}:{lineno}: {line}")


def check_init_core_before_hal(rc_text: str) -> tuple[int, int]:
    """INIT-01: find non-comment class_start core / hal line indices."""
    pos_core = -1
    pos_hal = -1
    for idx, raw in enumerate(rc_text.splitlines()):
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        if pos_core == -1 and re.match(r"^class_start\s+core\b", s):
            pos_core = idx
        if pos_hal == -1 and re.match(r"^class_start\s+hal\b", s):
            pos_hal = idx
    return pos_core, pos_hal


def check_miuicamera(tree: Path, repo: Path, targets: list[str]) -> None:
    import sys
    sys.path.insert(0, str(repo / "tools"))
    import fetch_patch_miuicamera as fpm

    if "system" in targets:
        cam_apk = tree / "system/system/priv-app/MiuiCamera/MiuiCamera.apk"
        fpm.verify_patched_apk(cam_apk, verify_sig=True)
        for lib_name in (*fpm.XIAOMI_LIBS.keys(), fpm.SHIM_NAME):
            lp = tree / "system/system/lib64" / lib_name
            if not lp.is_file():
                raise SystemExit(f"FAIL: missing MiuiCamera lib {lp}")
            if lib_name == fpm.SHIM_NAME:
                fpm.verify_elf64_shim(lp)
            else:
                fpm.verify_xiaomi_so(lp, lib_name)
        for rel in (
            "system/system/etc/public.libraries-xiaomi.txt",
            "system/system/etc/permissions/privapp-permissions-miuicamera.xml",
            "system/system/etc/default-permissions/default-permissions-miuicamera.xml",
            "system/system/etc/sysconfig/miuicamera-hiddenapi-package-whitelist.xml",
        ):
            cfg = tree / rel
            if not cfg.is_file():
                raise SystemExit(f"FAIL: missing MiuiCamera config {cfg}")
            if cfg.suffix == ".xml":
                ET.parse(cfg)
        sbp_lines = (tree / "system/system/build.prop").read_text(encoding="utf-8", errors="ignore").splitlines()
        if not any(l.startswith("persist.vendor.camera.privapp.list=") and "com.android.camera" in l for l in sbp_lines):
            raise SystemExit("FAIL: system/build.prop missing com.android.camera in persist.vendor.camera.privapp.list")
        if "ro.product.mod_device=vili_global" not in sbp_lines:
            raise SystemExit("FAIL: system/build.prop missing ro.product.mod_device=vili_global")
        print("  [PASS] system: MiuiCamera v6.7 APK, 5 ARM64 libs, XML configs & props verified")

    if "vendor" in targets:
        for png in fpm.LUT_PNGS:
            pp = tree / "vendor/etc" / png
            if not pp.is_file() or pp.stat().st_size == 0:
                raise SystemExit(f"FAIL: missing or empty Leica LUT PNG {pp}")
        vbp_lines = (tree / "vendor/build.prop").read_text(encoding="utf-8", errors="ignore").splitlines()
        if not any(l.startswith("vendor.camera.aux.packagelist=") and "com.android.camera" in l for l in vbp_lines):
            raise SystemExit("FAIL: vendor/build.prop missing com.android.camera in vendor.camera.aux.packagelist")
        vfc_lines = (tree / "vendor/etc/selinux/vendor_file_contexts").read_text(encoding="utf-8", errors="ignore").splitlines()
        for sphal_tok in ("libmialgo_utils", "libmibokeh_"):
            if not any(sphal_tok in l and "same_process_hal_file" in l for l in vfc_lines):
                raise SystemExit(f"FAIL: vendor_file_contexts missing same_process_hal_file entry for {sphal_tok}")
        for daemon_tok in ("libmialgoengine", "libcamerapostproc"):
            if any(daemon_tok in l and "same_process_hal_file" in l for l in vfc_lines):
                raise SystemExit(f"FAIL: vendor_file_contexts must NOT label daemon lib {daemon_tok} as same_process_hal_file")
        print(f"  [PASS] vendor: {len(fpm.LUT_PNGS)} Leica LUT PNGs, aux.packagelist & sphal labels verified (daemon libs preserved)")


def check_boot_defaults(tree: Path, repo: Path, rc: str) -> None:
    script = tree / "product/etc/vili_boot_defaults.sh"
    source = (repo / "init/vili_boot_defaults.sh").read_bytes()
    if script.is_symlink() or script.read_bytes() != source or b"\r" in source:
        raise SystemExit("FAIL: vili_boot_defaults.sh mismatch or CRLF")
    st = script.stat()
    label = os.getxattr(script, "security.selinux").rstrip(b"\0")
    if (st.st_uid, st.st_gid, st.st_mode & 0o7777, label) != (0, 0, 0o644, b"u:object_r:system_file:s0"):
        raise SystemExit("FAIL: vili_boot_defaults.sh ownership, mode or SELinux label")
    hook = "exec_background u:r:shell:s0 shell shell -- /system/bin/sh /product/etc/vili_boot_defaults.sh --apply"
    section, hooks = "", []
    for line in rc.splitlines():
        line = line.strip()
        if line.startswith(("on ", "service ")):
            section = line
        if line and not line.startswith("#") and "vili_boot_defaults.sh" in line:
            hooks.append((section, line))
    if hooks != [("on property:sys.boot_completed=1", hook)]:
        raise SystemExit("FAIL: missing, duplicate or misplaced vili_boot_defaults.sh boot hook")
    print("  [PASS] vili_boot_defaults.sh hook and script verified")


def check_del_apps(root: Path) -> None:
    """Use the same package identities for clean builds and dirty-flash installs."""
    for app, expected in KNOWN_PACKAGES.items():
        files = list((root / app).glob("*.apk"))
        if len(files) != 1 or not files[0].is_file() or files[0].is_symlink():
            raise SystemExit(f"FAIL: expected one regular APK in {root / app}")
        actual = parse_apk_package_name(files[0])
        if actual != expected:
            raise SystemExit(f"FAIL: {files[0]} has package {actual!r}, expected {expected!r}")
        if app == "ORelax":
            verify_orelax(files[0])
    print(f"  [PASS] {len(KNOWN_PACKAGES)} del-app manifests verified")


def main() -> None:
    args = sys.argv[1:]
    targets = list(PARTITIONS)
    if "--targets" in args:
        idx = args.index("--targets")
        try:
            targets = parse_targets(args[idx + 1])
        except (ValueError, IndexError) as error:
            raise SystemExit(f"FAIL: invalid --targets: {error}")
        del args[idx : idx + 2]
    if len(args) != 2:
        raise SystemExit("Usage: verify_rom_offline.py [--targets csv] <tree_dir> <repo_root>")
    tree = Path(args[0])
    repo = Path(args[1])
    tools = repo / "tools"

    print(f"=== [Verify 1/6] SELinux xattrs across target partitions: {targets} ===")
    for part in targets:
        check_selinux_xattrs(tree / part)

    print("=== [Verify 2/6] Zero stale preopt / fs-verity metadata ===")
    if any(p in targets for p in ("system", "system_ext", "vendor")):
        check_no_stale_preopt(tree, targets)
    else:
        print("  [SKIP] system/system_ext/vendor not in targets")

    print("=== [Verify 3/6] Re-check binary & DEX patches for target partitions ===")
    if "vendor" in targets:
        subprocess.run(["python3", str(tools / "patch_vili_vendor_hals.py"), "--check", str(tree / "vendor")], check=True)
    if "system" in targets:
        subprocess.run(["python3", str(tools / "patch_oplus_services.py"), "--check", str(tree / "system/system/framework/oplus-services.jar")], check=True)
        subprocess.run(["python3", str(tools / "patch_services_soundtrigger.py"), "--check", str(tree / "system/system/framework/services.jar")], check=True)
        subprocess.run(["python3", str(tools / "patch_oplus_perf_waits.py"), "--check", "--min-patched", "4", str(tree / "system/system")], check=True)
    if "system_ext" in targets:
        subprocess.run([
            "python3",
            str(tools / "patch_qspm_waits.py"),
            "--check",
            str(tree / "system_ext/lib64/libupdateprof.qti.so"),
            str(tree / "system_ext/lib64/libtrigger-handler.so"),
        ], check=True)
        subprocess.run(["python3", str(tools / "patch_oplus_perf_waits.py"), "--check", "--min-patched", "0", str(tree / "system_ext")], check=True)
        subprocess.run(["python3", str(tools / "patch_oplus_telephony.py"), "--check", str(tree / "system_ext/framework/oplus-telephony-common.jar")], check=True)
        subprocess.run(["python3", str(tools / "patch_camera_ext_waits.py"), "--check", str(tree / "system_ext/lib64/libcsextimpl.so")], check=True)

    print("=== [Verify 4/6] property_contexts conflict check ===")
    pctx_map = {
        "system": tree / "system/system/etc/selinux/plat_property_contexts",
        "system_ext": tree / "system_ext/etc/selinux/system_ext_property_contexts",
        "product": tree / "product/etc/selinux/product_property_contexts",
        "vendor": tree / "vendor/etc/selinux/vendor_property_contexts",
        "odm": tree / "odm/etc/selinux/odm_property_contexts",
    }
    # AUDIT-03: require property_contexts for every requested target partition.
    missing_pctx = [f"{k}:{v}" for k, v in pctx_map.items() if k in targets and not v.is_file()]
    if missing_pctx:
        raise SystemExit(f"FAIL: AUDIT-03 missing property_contexts for target(s): {missing_pctx}")
    pctx = [str(v) for v in pctx_map.values() if v.is_file()]
    subprocess.run(["python3", str(tools / "propctx_check.py"), *pctx], check=True)

    print("=== [Verify 5/6] product_file_contexts /dev/ion & oplus_dnsproxyd ===")
    pfc = tree / "product/etc/selinux/product_file_contexts"
    if pfc.is_file():
        pfc_txt = pfc.read_text(encoding="utf-8", errors="ignore")
        for req_path, req_ctx in (
            ("/dev/ion", "u:object_r:ion_device:s0"),
            ("/dev/socket/oplus_dnsproxyd", "u:object_r:dnsproxyd_socket:s0"),
        ):
            ok = any(
                len(parts) >= 2 and parts[0] == req_path and parts[1] == req_ctx
                for parts in (l.split() for l in pfc_txt.splitlines())
            )
            if not ok:
                raise SystemExit(f"FAIL: product_file_contexts missing '{req_path} {req_ctx}'")
        print("  [PASS] product_file_contexts contains /dev/ion (ion_device) & /dev/socket/oplus_dnsproxyd")

    print("=== [Verify 6/6] Display RROs, /mnt/vendor/my_* symlinks, brand & prop cleanup ===")
    if "system" in targets:
        subprocess.run([sys.executable, str(tools / "patch_vili_system.py"), "--check",
                        str(tree / "system/system")], check=True)
        # INIT-02: verify all 8 /mnt/vendor/my_* symlinks and their SELinux label.
        for name in (
            "my_product",
            "my_manifest",
            "my_stock",
            "my_region",
            "my_heytap",
            "my_bigball",
            "my_carrier",
            "my_engineering",
        ):
            lnk = tree / "system/mnt/vendor" / name
            if not lnk.is_symlink():
                raise SystemExit(f"FAIL: {lnk} is missing or not a symlink")
            if os.readlink(lnk) != f"/{name}":
                raise SystemExit(f"FAIL: {lnk} resolves to {os.readlink(lnk)!r}, expected '/{name}'")
            ctx = os.getxattr(str(lnk), b"security.selinux", follow_symlinks=False).rstrip(b"\x00")
            if ctx != b"u:object_r:mnt_vendor_file:s0":
                raise SystemExit(f"FAIL: {lnk} selinux ctx={ctx!r}, expected mnt_vendor_file")
        mm_lines = (tree / "system/my_manifest/build.prop").read_text(encoding="utf-8", errors="ignore").splitlines()
        for req in (
            "ro.product.brand=OnePlus",
            "ro.product.manufacturer=OnePlus",
            "ro.product.model=2107113SG",
            "ro.product.oplus_model=PJZ110",
            "ro.vendor.oplus.market.name=Xiaomi 11T Pro",
        ):
            if req not in mm_lines:
                raise SystemExit(f"FAIL: my_manifest/build.prop missing {req!r}")
        mp_lines = (tree / "system/my_product/build.prop").read_text(encoding="utf-8", errors="ignore").splitlines()
        hole_hits = [l for l in mp_lines if l == "ro.oplus.display.screenhole.positon=513,24:567,78"]
        if len(hole_hits) != 1:
            raise SystemExit(f"FAIL: expected exactly 1 screenhole=513,24:567,78, got {len(hole_hits)}")
        if "ro.oplus.fusionlight=false" not in mp_lines:
            raise SystemExit("FAIL: my_product/build.prop missing ro.oplus.fusionlight=false")
        for bad_prefix in (
            "ro.oplus.resolution.high=",
            "ro.oplus.resolution.low=",
            "persist.oplus.display.vrr=1",
            "ro.vendor.display.sensortype=",
            "ro.oplus.audio.effect.type=",
        ):
            bad = [l for l in mp_lines if l.startswith(bad_prefix)]
            if bad:
                raise SystemExit(f"FAIL: my_product/build.prop still has {bad!r}")
        disp_xml = (tree / "system/my_product/etc/permissions/oplus.product.display_features.xml").read_text(encoding="utf-8", errors="ignore")
        disp_xml_nc = re.sub(r"<!--.*?-->", "", disp_xml, flags=re.S)
        for bad_dfeat in (
            "oplus.software.display.origin_roundcorner_support",
            "oplus.software.display.dual_lightsensor_support",
        ):
            if re.search(r'<(?:oplus-)?feature\s+name="' + re.escape(bad_dfeat) + r'"', disp_xml_nc):
                raise SystemExit(f"FAIL: {bad_dfeat} is still active in oplus.product.display_features.xml!")
        ext_feat_path = tree / "system/my_product/etc/extension/com.oplus.oplus-feature.xml"
        if ext_feat_path.is_file():
            ext_nc = re.sub(r"<!--.*?-->", "", ext_feat_path.read_text(encoding="utf-8", errors="ignore"), flags=re.S)
            for req_ef in (
                "oplus.software.side_fingerprint",
                "oplus.software.radio.jp_signal_strength",
                "oplus.software.modify_apk_file_name",
            ):
                if not re.search(r'<(?:oplus-)?feature\s+name="' + re.escape(req_ef) + r'"', ext_nc):
                    raise SystemExit(f"FAIL: {req_ef} missing from com.oplus.oplus-feature.xml!")
            if re.search(r'<(?:oplus-)?feature\s+name="oplus\.software\.radio\.nsa_signal_optim"', ext_nc):
                raise SystemExit("FAIL: oplus.software.radio.nsa_signal_optim is still active in com.oplus.oplus-feature.xml!")
            if re.search(r'<(?:oplus-)?feature\s+name="oplus\.software\.radio\.virtualmodem_support"', ext_nc):
                raise SystemExit("FAIL: oplus.software.radio.virtualmodem_support is still active in com.oplus.oplus-feature.xml!")
        for audio_feat_rel in (
            "system/my_product/etc/permissions/oplus.product.features_audiox.xml",
            "system/my_product/etc/permissions/oplus.product.feature_multimedia_unique.xml",
            "system/my_product/etc/extension/com.oplus.oplus-feature.xml",
        ):
            afp = tree / audio_feat_rel
            if afp.is_file():
                af_nc = re.sub(r"<!--.*?-->", "", afp.read_text(encoding="utf-8", errors="ignore"), flags=re.S)
                for bad_af in (
                    "oplus.software.audio.audiox_support",
                    "oplus.software.audio.effect.combined",
                ):
                    if re.search(r'<(?:oplus-)?feature\s+name="' + re.escape(bad_af) + r'"', af_nc):
                        raise SystemExit(f"FAIL: {bad_af} is still active in {audio_feat_rel}!")
        ax_xml = tree / "system/my_product/etc/permissions/oplus.product.features_audiox.xml"
        if ax_xml.is_file():
            ax_nc = re.sub(r"<!--.*?-->", "", ax_xml.read_text(encoding="utf-8", errors="ignore"), flags=re.S)
            if not re.search(r'<(?:oplus-)?feature\s+name="oplus\.software\.audio\.audioeffect_support"', ax_nc):
                raise SystemExit("FAIL: oplus.software.audio.audioeffect_support missing from oplus.product.features_audiox.xml!")
        mm_audio_xml = tree / "system/my_product/etc/permissions/oplus.product.feature_multimedia_unique.xml"
        if mm_audio_xml.is_file():
            mm_nc = re.sub(r"<!--.*?-->", "", mm_audio_xml.read_text(encoding="utf-8", errors="ignore"), flags=re.S)
            if not re.search(r'<(?:oplus-)?feature\s+name="oplus\.software\.audio\.dualspk_support"', mm_nc):
                raise SystemExit("FAIL: oplus.software.audio.dualspk_support missing from oplus.product.feature_multimedia_unique.xml!")
        sukisu_apk = tree / "system/my_stock/del-app/SukiSU/com.sukisu.nova-preload.apk"
        if not sukisu_apk.is_file() or (tree / "system/my_stock/del-app/SukiSU/SukiSU.apk").exists():
            raise SystemExit("FAIL: expected my_stock/del-app/SukiSU/com.sukisu.nova-preload.apk (and no legacy SukiSU.apk)")
        sys_init_txt = (tree / "system/system/etc/init/hw/init.rc").read_text(encoding="utf-8", errors="ignore")
        pos_core, pos_hal = check_init_core_before_hal(sys_init_txt)
        if pos_core == -1 or pos_hal == -1 or pos_core > pos_hal:
            raise SystemExit(f"FAIL: system init.rc class_start core (line {pos_core + 1}) must appear before class_start hal (line {pos_hal + 1})")
        ov_dir = tree / "system/my_product/overlay"
        bad_ov = [p.name for p in ov_dir.iterdir() if "23821" in p.name or "23893" in p.name] if ov_dir.is_dir() else []
        if bad_ov:
            raise SystemExit(f"FAIL: stale OnePlus 13 overlays left in my_product/overlay: {bad_ov}")
        vintf_txt = (tree / "system/system/etc/vintf/manifest.xml").read_text(encoding="utf-8", errors="ignore")
        for bad_hal in ("vendor.oplus.hardware.commondcs", "vendor.oplus.hardware.osense.client"):
            if bad_hal in vintf_txt:
                raise SystemExit(f"FAIL: VINTF manifest still declares {bad_hal}")
        for req_dir, desc in (
            ("system/my_stock/priv-app/KeKeMarket", "OPPO App Store direct install"),
            ("system/my_stock/priv-app/KeKeUserCenter", "OPPO/HeyTap Account Center"),
            ("system/my_stock/app/CardService", "ColorOS Fluid Cloud / CardService"),
            ("system/my_stock/app/RomUpdate", "ColorOS RUS config database"),
        ):
            if not (tree / req_dir).is_dir():
                raise SystemExit(f"FAIL: {req_dir} is missing (required for {desc})")
        check_del_apps(tree / "system/my_stock/del-app")
        therm_xml = tree / "system/my_stock/etc/ThermalServiceConfig/sys_thermal_config.xml"
        if therm_xml.is_file():
            troot = ET.fromstring(therm_xml.read_text(encoding="utf-8"))
            for tag in ("isOpen", "is_feature_on"):
                el = troot.find(tag)
                if el is None or (el.text or "").strip() != "0":
                    raise SystemExit(f"FAIL: sys_thermal_config.xml <{tag}> is not 0")
        games = tree / "system/my_stock/priv-app/OplusGames/OplusGames.apk"
        if not games.is_file() or parse_apk_package_name(games) != "com.oplus.games":
            raise SystemExit("FAIL: missing or incorrect Game Space (OplusGames)")
        if (tree / "system/my_stock/del-app/Gamecenter").exists():
            raise SystemExit("FAIL: Game Center should not be bundled with Game Space")
        print("  [PASS] system: /mnt/vendor/my_* symlinks, OnePlus brand, props, XML, init.rc order, overlays, VINTF, KeKeMarket & ColorOS ecosystem apps clean")

    if "system_ext" in targets:
        loc_rc = tree / "system_ext/etc/init/loc_sys_service.rc"
        if loc_rc.is_file():
            loc_lines = [l.strip() for l in loc_rc.read_text(encoding="utf-8", errors="ignore").splitlines()]
            if any(l.startswith("start loc_sys_service") for l in loc_lines):
                raise SystemExit("FAIL: loc_sys_service.rc still has active start loc_sys_service!")
            if "disabled" not in loc_lines:
                raise SystemExit("FAIL: loc_sys_service.rc missing 'disabled' directive!")
            print("  [PASS] system_ext: loc_sys_service.rc disabled")
        cpt_xml = tree / "system_ext/oplus/oplus_cpt_list.xml"
        if not cpt_xml.is_file():
            raise SystemExit("FAIL: missing system_ext/oplus/oplus_cpt_list.xml")
        cpt_root = ET.fromstring(cpt_xml.read_text(encoding="utf-8"))
        bcms = {el.text.strip() for el in cpt_root.findall("bcm") if el.text}
        if "com.heytap.market" not in bcms:
            raise SystemExit("FAIL: system_ext/oplus/oplus_cpt_list.xml missing <bcm>com.heytap.market</bcm>")
        print("  [PASS] system_ext: oplus_cpt_list.xml has <bcm>com.heytap.market</bcm> (OplusModelUtil CPT 740)")
        sebp = tree / "system_ext/etc/build.prop"
        if not sebp.is_file():
            raise SystemExit("FAIL: missing system_ext/etc/build.prop")
        sebp_lines = sebp.read_text(encoding="utf-8", errors="ignore").splitlines()
        if "persist.sys.horae.enable=0" not in sebp_lines or any(l == "persist.sys.horae.enable=1" for l in sebp_lines):
            raise SystemExit("FAIL: system_ext/etc/build.prop must set persist.sys.horae.enable=0 (and not 1)")
        print("  [PASS] system_ext: persist.sys.horae.enable=0 verified (horae disabled; Xiaomi thermal HAL kept)")

    if "product" in targets:
        rro_specs = [
            (tree / "product/overlay/ViliFrameworkOverlay/ViliFrameworkOverlay.apk", "android", ("V 102 H 27", "rounded_corner_radius")),
            (tree / "product/overlay/ViliOplusFrameworkOverlay/ViliOplusFrameworkOverlay.apk", "oplus", ("config_oplusMainDisplaySoftRoundedCornerEnable", "false")),
        ]
        for apk, target_pkg, res_tokens in rro_specs:
            if not apk.is_file():
                raise SystemExit(f"FAIL: Missing overlay APK {apk}")
            mtree = subprocess.check_output(["aapt2", "dump", "xmltree", str(apk), "--file", "AndroidManifest.xml"], text=True)
            # RRO-01: require exact targetPackage value (not a prefix match).
            if not re.search(r'targetPackage\([^)]*\)=["\']?' + re.escape(target_pkg) + r'(?:["\']|\s|$)', mtree):
                raise SystemExit(f"FAIL: {apk.name} targetPackage != {target_pkg}\n{mtree}")
            if not re.search(r'isStatic\([^)]*\)=\s*(?:true|0xffffffff)', mtree):
                raise SystemExit(f"FAIL: {apk.name} isStatic is not true\n{mtree}")
            if not re.search(r'hasCode\([^)]*\)=\s*(?:false|0x0\b)', mtree):
                raise SystemExit(f"FAIL: {apk.name} hasCode is not false\n{mtree}")
            if not re.search(r'targetSdkVersion\([^)]*\)=\s*(?:\(type 0x10\)0x25|37\b)', mtree):
                raise SystemExit(f"FAIL: {apk.name} targetSdkVersion is not 37\n{mtree}")
            rdump = subprocess.check_output(["aapt2", "dump", "resources", str(apk)], text=True)
            if target_pkg == "android":
                check_vili_display(repo, rdump)
            for tok in res_tokens:
                if tok not in rdump:
                    raise SystemExit(f"FAIL: {apk.name} resources missing {tok!r}")
        zz_rc = tree / "product/etc/init/zz_vili_port.rc"
        zz_text = zz_rc.read_text(encoding="utf-8")
        check_cne_boot(tree, repo, zz_text)
        check_boot_defaults(tree, repo, zz_text)
        zz_lines = [l.strip() for l in zz_text.splitlines()]
        for req_zz in (
            "setprop vendor.fingerprint.aidl.support 0",
            "setprop persist.vendor.sensors.allow_non_default_discovery true",
            "setprop persist.sys.horae.enable 0",
            "on property:sys.usb.config=mtp,adb && property:sys.usb.configfs=2",
        ):
            if req_zz not in zz_lines:
                raise SystemExit(f"FAIL: product/etc/init/zz_vili_port.rc missing {req_zz!r}")
        if not any(l.startswith("setprop persist.vendor.camera.privapp.list ") and "com.android.camera" in l for l in zz_lines):
            raise SystemExit("FAIL: product/etc/init/zz_vili_port.rc missing com.android.camera in persist.vendor.camera.privapp.list")
        if any(l.startswith("class_start early_hal") for l in zz_lines):
            raise SystemExit("FAIL: product/etc/init/zz_vili_port.rc still has active class_start early_hal!")
        pbp_lines = (tree / "product/etc/build.prop").read_text(encoding="utf-8", errors="ignore").splitlines()
        if "ro.logd.size=8M" not in pbp_lines:
            raise SystemExit("FAIL: product/etc/build.prop missing ro.logd.size=8M")
        bad_traced_port = [
            l for l in pbp_lines
            if l.startswith("traced.relay_producer_port=") and l.split("=", 1)[1].strip()
        ]
        if bad_traced_port:
            raise SystemExit(
                f"FAIL: product/etc/build.prop still sets {bad_traced_port!r} "
                "(vili kernel lacks CONFIG_VSOCKETS; traced cannot listen on vsock)"
            )
        # POL-01: enforce radio SELinux redline on both source CIL and built product_sepolicy.cil.
        repo_cil = repo / "sepolicy/vili_sepolicy.cil"
        if repo_cil.is_file():
            check_radio_sepolicy_redline(repo_cil)
        prod_cil = tree / "product/etc/selinux/product_sepolicy.cil"
        if prod_cil.is_file():
            check_radio_sepolicy_redline(prod_cil)
        print("  [PASS] product: ViliFrameworkOverlay, ViliOplusFrameworkOverlay, zz_vili_port.rc, ro.logd.size=8M, traced vsock relay disabled & POL-01 redline verified")

    if any(p in targets for p in ("system", "vendor")):
        check_miuicamera(tree, repo, targets)

    print("=== ALL OFFLINE CHECKS PASSED ===")


if __name__ == "__main__":
    main()
