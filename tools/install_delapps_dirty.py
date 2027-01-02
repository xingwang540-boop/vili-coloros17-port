#!/usr/bin/env python3
"""Read-only inspector and opt-in idempotent installer for restored ColorOS del-apps.

After a dirty flash (keeping /data), ColorOS does not automatically reinstall newly restored
APKs under /my_stock/del-app/. This helper:
  --check:           strictly read-only check of on-device /my_stock/del-app APKs and install status
  --install <list>:  opt-in pull + `adb install -r` for named apps or `all` (cleans temp files)

Package names are verified directly against each APK's binary AndroidManifest.xml (AXML)
using a built-in pure-Python parser (works without aapt2 on Windows) and cross-checked with
aapt2 when available. Both --check and --install share the exact same resolution logic.
"""
from __future__ import annotations

import argparse
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

DEL_APPS = (
    "Melody",
    "Health",
    "BackupAndRestore",
    "OcrScanner",
    "OplusDocumentsReader",
    "OppoTranslation",
    "Shortcuts",
)

# Verified directly from Fix 7 super.img system_a EROFS main APK AndroidManifest.xml
# (see diag/fix8_research.md section 2).
KNOWN_PACKAGES: dict[str, str] = {
    "Melody": "com.oplus.melody",
    "Health": "com.heytap.health",
    "BackupAndRestore": "com.coloros.backuprestore",
    "OcrScanner": "com.coloros.ocrscanner",
    "OplusDocumentsReader": "andes.oplus.documentsreader",
    "OppoTranslation": "com.coloros.translate",
    "Shortcuts": "com.coloros.shortcuts",
}

_RES_XML_TYPE = 0x0003
_RES_STRING_POOL_TYPE = 0x0001
_RES_XML_START_ELEMENT_TYPE = 0x0102
_UTF8_FLAG = 1 << 8
_NO_INDEX = 0xFFFFFFFF
_TYPE_STRING = 0x03


def _read_utf8_len(data: bytes, pos: int) -> tuple[int, int]:
    first = data[pos]
    pos += 1
    if first & 0x80:
        second = data[pos]
        pos += 1
        return ((first & 0x7F) << 8) | second, pos
    return first, pos


def _read_utf16_len(data: bytes, pos: int) -> tuple[int, int]:
    first = struct.unpack_from("<H", data, pos)[0]
    pos += 2
    if first & 0x8000:
        second = struct.unpack_from("<H", data, pos)[0]
        pos += 2
        return ((first & 0x7FFF) << 16) | second, pos
    return first, pos


def _parse_string_pool(data: bytes, offset: int, chunk_size: int) -> list[str]:
    if offset + 28 > len(data) or chunk_size < 28:
        raise ValueError("Truncated AXML string pool header")
    _, header_size, total_size = struct.unpack_from("<HHI", data, offset)
    if header_size < 28 or offset + total_size > len(data):
        raise ValueError("Invalid AXML string pool bounds")
    string_count, _style_count, flags, strings_start, _styles_start = struct.unpack_from("<IIIII", data, offset + 8)
    is_utf8 = bool(flags & _UTF8_FLAG)
    offsets_base = offset + header_size
    if offsets_base + string_count * 4 > offset + total_size:
        raise ValueError("Invalid AXML string offset table")
    str_base = offset + strings_start
    strings: list[str] = []
    for i in range(string_count):
        rel = struct.unpack_from("<I", data, offsets_base + i * 4)[0]
        pos = str_base + rel
        if pos >= offset + total_size:
            raise ValueError(f"AXML string[{i}] offset out of bounds")
        if is_utf8:
            _u16_len, pos = _read_utf8_len(data, pos)
            byte_len, pos = _read_utf8_len(data, pos)
            if pos + byte_len > offset + total_size:
                raise ValueError(f"AXML UTF-8 string[{i}] out of bounds")
            strings.append(data[pos : pos + byte_len].decode("utf-8", errors="replace"))
        else:
            u16_len, pos = _read_utf16_len(data, pos)
            byte_len = u16_len * 2
            if pos + byte_len > offset + total_size:
                raise ValueError(f"AXML UTF-16 string[{i}] out of bounds")
            strings.append(data[pos : pos + byte_len].decode("utf-16le", errors="replace"))
    return strings


def parse_axml_package_name(data: bytes) -> str | None:
    """Extract `<manifest package="...">` from raw Android Binary XML bytes."""
    if len(data) < 8:
        raise ValueError("AXML too short")
    root_type, root_hdr_size, root_total_size = struct.unpack_from("<HHI", data, 0)
    if root_type != _RES_XML_TYPE or root_hdr_size < 8 or root_total_size > len(data):
        raise ValueError(f"Not a valid AXML header (type={root_type:#x})")

    strings: list[str] = []
    pos = root_hdr_size
    end = root_total_size
    while pos + 8 <= end:
        ctype, chdr_size, csize = struct.unpack_from("<HHI", data, pos)
        if csize < 8 or pos + csize > end:
            raise ValueError(f"Invalid AXML chunk at {pos:#x} (type={ctype:#x}, size={csize})")
        if ctype == _RES_STRING_POOL_TYPE:
            strings = _parse_string_pool(data, pos, csize)
        elif ctype == _RES_XML_START_ELEMENT_TYPE:
            if pos + 36 > pos + csize:
                raise ValueError("Truncated AXML start element")
            ext_off = pos + chdr_size
            _ns_idx, name_idx, attr_start, attr_size, attr_count = struct.unpack_from("<IIHHH", data, ext_off)
            if name_idx < len(strings) and strings[name_idx] == "manifest":
                if attr_size < 20:
                    raise ValueError(f"Unexpected AXML attr_size={attr_size}")
                attr_pos = ext_off + attr_start
                for _ in range(attr_count):
                    if attr_pos + attr_size > pos + csize:
                        raise ValueError("Truncated AXML manifest attribute")
                    _a_ns, a_name, a_raw, _tv_size, _tv_res0, tv_type, tv_data = struct.unpack_from(
                        "<IIIHBBI", data, attr_pos
                    )
                    if a_name < len(strings) and strings[a_name] == "package":
                        if a_raw != _NO_INDEX and a_raw < len(strings):
                            val = strings[a_raw].strip()
                            return val or None
                        if tv_type == _TYPE_STRING and tv_data < len(strings):
                            val = strings[tv_data].strip()
                            return val or None
                    attr_pos += attr_size
                return None
        pos += csize
    return None


def parse_apk_package_name(apk_path: Path) -> str | None:
    """Read `<manifest package="...">` directly from an APK's AndroidManifest.xml."""
    with zipfile.ZipFile(apk_path, "r") as zf:
        if "AndroidManifest.xml" not in zf.namelist():
            raise ValueError(f"Missing AndroidManifest.xml in {apk_path}")
        raw = zf.read("AndroidManifest.xml")
    return parse_axml_package_name(raw)


def resolve_apk_package(local_apk: Path) -> str:
    """Resolve exact package name from APK manifest; refuse guessing on failure."""
    pkg: str | None = None
    axml_err: Exception | None = None
    try:
        pkg = parse_apk_package_name(local_apk)
    except Exception as exc:
        axml_err = exc

    aapt2 = shutil.which("aapt2")
    aapt2_pkg: str | None = None
    if aapt2:
        r = subprocess.run([aapt2, "dump", "packagename", str(local_apk)], capture_output=True, text=True)
        if r.returncode == 0 and r.stdout.strip():
            aapt2_pkg = r.stdout.strip().splitlines()[0].strip()

    if pkg and aapt2_pkg and pkg != aapt2_pkg:
        raise ValueError(f"Manifest mismatch for {local_apk.name}: axml={pkg!r} vs aapt2={aapt2_pkg!r}")
    resolved = pkg or aapt2_pkg
    if not resolved:
        detail = f" ({axml_err})" if axml_err else ""
        raise ValueError(f"Cannot parse package name from {local_apk}{detail}")
    return resolved


def resolve_expected_package(app_name: str) -> str:
    pkg = KNOWN_PACKAGES.get(app_name)
    if not pkg:
        raise SystemExit(f"ERROR: unknown del-app {app_name!r}; allowed: {', '.join(DEL_APPS)}")
    return pkg


def default_adb() -> str:
    repo = Path(__file__).resolve().parent.parent
    local = repo / "ROM_成品_一鍵刷機包" / "platform-tools" / ("adb.exe" if sys.platform == "win32" else "adb")
    if local.is_file():
        return str(local)
    return shutil.which("adb") or "adb"


def run_adb(adb: str, serial: str | None, *args: str, check: bool = False) -> subprocess.CompletedProcess[str]:
    cmd = [adb]
    if serial:
        cmd.extend(["-s", serial])
    cmd.extend(args)
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=check)


def list_device_delapps(adb: str, serial: str | None) -> dict[str, list[tuple[str, int]]]:
    found: dict[str, list[tuple[str, int]]] = {}
    for app in DEL_APPS:
        r = run_adb(
            adb,
            serial,
            "shell",
            f"find /my_stock/del-app/{app} -maxdepth 2 -name '*.apk' -exec stat -c '%s %n' {{}} + 2>/dev/null",
        )
        apks: list[tuple[str, int]] = []
        for line in r.stdout.splitlines():
            parts = line.strip().split(maxsplit=1)
            if len(parts) == 2 and parts[0].isdigit() and parts[1].endswith(".apk"):
                apks.append((parts[1], int(parts[0])))
        if apks:
            found[app] = sorted(apks)
    return found


def list_installed_packages(adb: str, serial: str | None) -> set[str]:
    r = run_adb(adb, serial, "shell", "cmd package list packages --user 0", check=True)
    pkgs: set[str] = set()
    for line in r.stdout.splitlines():
        line = line.strip()
        if line.startswith("package:"):
            pkgs.add(line.split("package:", 1)[1].strip())
    return pkgs


def inspect_delapp_status(
    on_device: dict[str, list[tuple[str, int]]],
    installed: set[str],
    app: str,
) -> dict[str, object]:
    """Unified status descriptor shared by both --check and --install."""
    expected_pkg = resolve_expected_package(app)
    apks = on_device.get(app, [])
    return {
        "app": app,
        "expected_pkg": expected_pkg,
        "apks": apks,
        "present": bool(apks),
        "installed": expected_pkg in installed,
    }


def parse_selection(raw: str) -> list[str]:
    if raw.strip().lower() == "all":
        return list(DEL_APPS)
    items = [x.strip() for x in raw.split(",") if x.strip()]
    unknown = [x for x in items if x not in DEL_APPS]
    if not items or unknown:
        raise SystemExit(f"ERROR: invalid app selection {raw!r}; allowed: {', '.join(DEL_APPS)}, or all")
    return list(dict.fromkeys(items))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--adb", default=default_adb(), help="Path to adb binary")
    ap.add_argument("--serial", default=None, help="Target device serial")
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="Read-only check of /my_stock/del-app APKs and install state")
    mode.add_argument("--install", metavar="NAMES|all", help="Pull and install selected del-apps via `adb install -r`")
    ap.add_argument("--force", action="store_true", help="Reinstall even if expected package is already installed in user 0")
    args = ap.parse_args(argv)

    dev = run_adb(args.adb, args.serial, "get-state")
    if dev.returncode != 0 or dev.stdout.strip() != "device":
        raise SystemExit(
            f"ERROR: ADB device unavailable (rc={dev.returncode}, out={dev.stdout.strip()!r}, err={dev.stderr.strip()!r})"
        )

    on_device = list_device_delapps(args.adb, args.serial)
    installed = list_installed_packages(args.adb, args.serial)

    if args.check:
        print("=== Restored ColorOS del-app status (read-only) ===")
        present_cnt = 0
        installed_cnt = 0
        for app in DEL_APPS:
            st = inspect_delapp_status(on_device, installed, app)
            expected_pkg = st["expected_pkg"]
            apks = st["apks"]
            is_inst = bool(st["installed"])
            if is_inst:
                installed_cnt += 1
            pkg_state = f"installed ({expected_pkg})" if is_inst else f"missing ({expected_pkg})"
            if apks:
                present_cnt += 1
                desc = ", ".join(f"{p} ({sz:,} B)" for p, sz in apks)
                print(f"  [PRESENT] {app:22s} | {pkg_state:40s} | {desc}")
            else:
                print(f"  [ABSENT]  {app:22s} | {pkg_state:40s} | (not in /my_stock/del-app/)")
        print(f"Summary: {present_cnt}/{len(DEL_APPS)} del-app dirs present, {installed_cnt}/{len(DEL_APPS)} installed in user 0")
        return 0

    selected = parse_selection(args.install)
    with tempfile.TemporaryDirectory(prefix="vili_delapps_") as td:
        tmpdir = Path(td)
        for app in selected:
            st = inspect_delapp_status(on_device, installed, app)
            expected_pkg = str(st["expected_pkg"])
            apks = list(st["apks"])
            if not apks:
                print(f"  [SKIP] {app}: no APK found in /my_stock/del-app/{app}")
                continue
            if not args.force and st["installed"]:
                print(f"  [OK]   {app}: {expected_pkg} already installed (use --force to reinstall)")
                continue
            for remote_apk, size in apks:
                if size <= 0:
                    print(f"  [SKIP] {app}: {remote_apk} is empty (0 B)")
                    continue
                safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", Path(remote_apk).name)
                local_apk = tmpdir / f"{app}_{safe_name}"
                print(f"  [PULL] {remote_apk} ({size:,} B) ...")
                pr = run_adb(args.adb, args.serial, "pull", remote_apk, str(local_apk))
                if pr.returncode != 0 or not local_apk.is_file():
                    raise SystemExit(f"ERROR: failed to pull {remote_apk}: {pr.stderr.strip()}")
                try:
                    pkg = resolve_apk_package(local_apk)
                except ValueError as exc:
                    raise SystemExit(f"ERROR: refusing to install {app} ({remote_apk}): {exc}") from exc
                if pkg != expected_pkg:
                    raise SystemExit(
                        f"ERROR: refusing blind install for {app}: manifest package {pkg!r} != expected {expected_pkg!r}"
                    )
                if not args.force and pkg in installed:
                    print(f"  [OK]   {app}: {pkg} already installed")
                    continue
                print(f"  [INST] {app} ({pkg}) ...")
                ir = run_adb(args.adb, args.serial, "install", "-r", str(local_apk))
                if ir.returncode != 0 or "Success" not in (ir.stdout + ir.stderr):
                    raise SystemExit(
                        f"ERROR: adb install -r failed for {app} ({pkg}): {ir.stdout.strip()} {ir.stderr.strip()}"
                    )
                # Re-query user 0 packages to confirm registration actually succeeded.
                installed = list_installed_packages(args.adb, args.serial)
                if pkg not in installed:
                    raise SystemExit(f"ERROR: {app} ({pkg}) reported Success but is absent from user 0 package list!")
                print(f"  [DONE] {app}: {pkg} verified installed in user 0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
