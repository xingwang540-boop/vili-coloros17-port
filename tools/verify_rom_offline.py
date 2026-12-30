#!/usr/bin/env python3
"""Offline verification gate for Xiaomi 11T Pro (vili) ColorOS 17 ROM build.

Checks:
1. Every file/dir/symlink in system, system_ext, product, vendor has a security.selinux xattr.
2. Zero stale .odex/.vdex/.art/.fsv_meta files remain for patched jars/binaries.
3. Re-verifies composer-service, audio.primary.*.so, oplus-services.jar, services.jar,
   libupdateprof.qti.so, libtrigger-handler.so with --check.
4. Verifies property_contexts has 0 conflicts across all 5 partitions.
"""
import os
import subprocess
import sys
from pathlib import Path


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


def check_no_stale_preopt(tree: Path) -> None:
    stale = []
    for rel in [
        "system/system/framework/oplus-services.jar.fsv_meta",
        "system/system/framework/services.jar.fsv_meta",
        "system/system/bin/surfaceflinger.fsv_meta",
        "system_ext/lib64/libupdateprof.qti.so.fsv_meta",
        "system_ext/lib64/libtrigger-handler.so.fsv_meta",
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
    if stale:
        for s in stale:
            print(f"  STALE preopt/fsv_meta: {s}")
        raise SystemExit("FAIL: Stale preopt/fsv_meta files found!")
    print("  [PASS] Zero stale preopt/fsv_meta files for patched targets")


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit("Usage: verify_rom_offline.py <tree_dir> <repo_root>")
    tree = Path(sys.argv[1])
    repo = Path(sys.argv[2])
    tools = repo / "tools"

    print("=== [Verify 1/4] SELinux xattrs across all modified partitions ===")
    for part in ("system", "system_ext", "product", "vendor"):
        check_selinux_xattrs(tree / part)

    print("=== [Verify 2/4] Zero stale preopt / fs-verity metadata ===")
    check_no_stale_preopt(tree)

    print("=== [Verify 3/4] Re-check all binary & DEX patches ===")
    subprocess.run(["python3", str(tools / "patch_vili_vendor_hals.py"), "--check", str(tree / "vendor")], check=True)
    subprocess.run(["python3", str(tools / "patch_oplus_services.py"), "--check", str(tree / "system/system/framework/oplus-services.jar")], check=True)
    subprocess.run(["python3", str(tools / "patch_services_soundtrigger.py"), "--check", str(tree / "system/system/framework/services.jar")], check=True)
    subprocess.run([
        "python3",
        str(tools / "patch_qspm_waits.py"),
        "--check",
        str(tree / "system_ext/lib64/libupdateprof.qti.so"),
        str(tree / "system_ext/lib64/libtrigger-handler.so"),
    ], check=True)

    print("=== [Verify 4/4] property_contexts conflict check ===")
    pctx = [
        str(tree / "system/system/etc/selinux/plat_property_contexts"),
        str(tree / "system_ext/etc/selinux/system_ext_property_contexts"),
        str(tree / "product/etc/selinux/product_property_contexts"),
        str(tree / "vendor/etc/selinux/vendor_property_contexts"),
        str(tree / "odm/etc/selinux/odm_property_contexts"),
    ]
    pctx = [p for p in pctx if Path(p).is_file()]
    subprocess.run(["python3", str(tools / "propctx_check.py"), *pctx], check=True)

    print("=== [Verify 5/5] product_file_contexts /dev/ion & oplus_dnsproxyd ===")
    pfc = tree / "product/etc/selinux/product_file_contexts"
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
    print("=== ALL OFFLINE CHECKS PASSED ===")


if __name__ == "__main__":
    main()
