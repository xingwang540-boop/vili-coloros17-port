#!/usr/bin/env python3
"""Read-only inspector and opt-in idempotent installer for restored ColorOS del-apps.

After a dirty flash (keeping /data), ColorOS does not automatically reinstall newly restored
APKs under /my_stock/del-app/. This helper:
  --check:           strictly read-only check of on-device /my_stock/del-app APKs and install status
  --install <list>:  opt-in pull + `adb install -r` for named apps or `all` (cleans temp files)
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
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

# Known package names (used only as hint; actual package name is resolved via pm/aapt when available).
KNOWN_PACKAGES = {
    "Melody": "com.heytap.headset",
    "Health": "com.heytap.health",
    "BackupAndRestore": "com.coloros.backuprestore",
    "OcrScanner": "com.coloros.ocrscanner",
    "OplusDocumentsReader": "com.oplus.documentsreader",
    "OppoTranslation": "com.coloros.translate",
    "Shortcuts": "com.coloros.shortcuts",
}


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
        r = run_adb(adb, serial, "shell", f"find /my_stock/del-app/{app} -maxdepth 2 -name '*.apk' -exec stat -c '%s %n' {{}} + 2>/dev/null")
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


def resolve_apk_package(local_apk: Path, hint_pkg: str | None) -> str | None:
    aapt2 = shutil.which("aapt2")
    if aapt2:
        r = subprocess.run([aapt2, "dump", "packagename", str(local_apk)], capture_output=True, text=True)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip().splitlines()[0].strip()
    return hint_pkg


def parse_selection(raw: str) -> list[str]:
    if raw.strip().lower() == "all":
        return list(DEL_APPS)
    items = [x.strip() for x in raw.split(",") if x.strip()]
    unknown = [x for x in items if x not in DEL_APPS]
    if not items or unknown:
        raise SystemExit(f"ERROR: invalid app selection {raw!r}; allowed: {', '.join(DEL_APPS)}, or all")
    # Deduplicate preserving order
    return list(dict.fromkeys(items))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--adb", default=default_adb(), help="Path to adb binary")
    ap.add_argument("--serial", default=None, help="Target device serial")
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="Read-only check of /my_stock/del-app APKs and install state")
    mode.add_argument("--install", metavar="NAMES|all", help="Pull and install selected del-apps via `adb install -r`")
    ap.add_argument("--force", action="store_true", help="Reinstall even if known package is already installed in user 0")
    args = ap.parse_args()

    dev = run_adb(args.adb, args.serial, "get-state")
    if dev.returncode != 0 or dev.stdout.strip() != "device":
        raise SystemExit(f"ERROR: ADB device unavailable (rc={dev.returncode}, out={dev.stdout.strip()!r}, err={dev.stderr.strip()!r})")

    on_device = list_device_delapps(args.adb, args.serial)
    installed = list_installed_packages(args.adb, args.serial)

    if args.check:
        print("=== Restored ColorOS del-app status (read-only) ===")
        for app in DEL_APPS:
            apks = on_device.get(app, [])
            hint = KNOWN_PACKAGES.get(app)
            pkg_state = "installed" if (hint and hint in installed) else "not-installed-or-unknown"
            if apks:
                desc = ", ".join(f"{p} ({sz:,} B)" for p, sz in apks)
                print(f"  [PRESENT] {app:22s} | {pkg_state:24s} | {desc}")
            else:
                print(f"  [ABSENT]  {app:22s} | {pkg_state:24s} | (not in /my_stock/del-app/)")
        print(f"Summary: {len(on_device)}/{len(DEL_APPS)} del-app dirs present on device")
        return

    selected = parse_selection(args.install)
    with tempfile.TemporaryDirectory(prefix="vili_delapps_") as td:
        tmpdir = Path(td)
        for app in selected:
            apks = on_device.get(app, [])
            if not apks:
                print(f"  [SKIP] {app}: no APK found in /my_stock/del-app/{app}")
                continue
            hint = KNOWN_PACKAGES.get(app)
            if not args.force and hint and hint in installed:
                print(f"  [OK]   {app}: {hint} already installed (use --force to reinstall)")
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
                pkg = resolve_apk_package(local_apk, hint)
                if not args.force and pkg and pkg in installed:
                    print(f"  [OK]   {app}: {pkg} already installed")
                    continue
                print(f"  [INST] {app} ({local_apk.name}) ...")
                ir = run_adb(args.adb, args.serial, "install", "-r", str(local_apk))
                if ir.returncode != 0 or "Success" not in (ir.stdout + ir.stderr):
                    raise SystemExit(f"ERROR: adb install -r failed for {app}: {ir.stdout.strip()} {ir.stderr.strip()}")
                print(f"  [DONE] {app}: Success")
                if pkg:
                    installed.add(pkg)


if __name__ == "__main__":
    main()
