#!/usr/bin/env python3
"""Single-package DE SELinux diagnostic and opt-in relabel helper for com.heytap.market.

Why this exists:
  `com.heytap.market` (KeKeMarket) is a targetSdk 36 priv-app under /my_stock/priv-app/KeKeMarket/.
  On dirty-flashed devices:
    - /data/user/0/com.heytap.market    has u:object_r:privapp_data_file:s0:c512,c768 (correct)
    - /data/user_de/0/com.heytap.market may retain u:object_r:app_data_file:... (legacy label)
  This tool:
    --check:  strictly read-only audit of CE vs DE UID, SELinux context, inode, and dmesg AVCs
    --apply:  opt-in single-directory `chcon -R` ONLY when BOTH --apply and
              --confirm-relabel-market-de are explicitly provided.
              Never clears data, never runs pm clear, never runs global restorecon,
              never relaxes SELinux policy.
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

PKG = "com.heytap.market"
PRIVAPP_PREFIX = "package:/my_stock/priv-app/KeKeMarket/"
CE_DIR = "/data/user/0/com.heytap.market"
DE_DIR = "/data/user_de/0/com.heytap.market"
EXPECTED_CE_CTX = "u:object_r:privapp_data_file:s0:c512,c768"
CONFIRM_FLAG = "--confirm-relabel-market-de"


def default_adb() -> str:
    repo = Path(__file__).resolve().parent.parent
    local = repo / "ROM_成品_一鍵刷機包" / "platform-tools" / ("adb.exe" if sys.platform == "win32" else "adb")
    if local.is_file():
        return str(local)
    return shutil.which("adb") or "adb"


def adb_shell_root(adb: str, serial: str | None, cmd: str) -> subprocess.CompletedProcess[str]:
    full = [adb]
    if serial:
        full.extend(["-s", serial])
    quoted = cmd.replace("'", "'\"'\"'")
    full.extend(["shell", f"su -c '{quoted}'"])
    return subprocess.run(full, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20)


def parse_stat_line(line: str) -> tuple[int, int, str, str, str] | None:
    """Parse `stat -c '%u %g %i %F %C'`: (uid, gid, inode, file_type, context)."""
    parts = line.strip().split(maxsplit=4)
    if len(parts) < 5:
        return None
    # File type may contain spaces (e.g. 'symbolic link'), so match from right/left carefully.
    m = re.match(r"^(\d+)\s+(\d+)\s+(\d+)\s+(.+?)\s+(u:object_r:\S+|\?)$", line.strip())
    if not m:
        return None
    return int(m.group(1)), int(m.group(2)), m.group(3), m.group(4).strip(), m.group(5).strip()


def inspect_state(adb: str, serial: str | None) -> dict[str, object]:
    pm_r = adb_shell_root(adb, serial, f"pm path {PKG}")
    pm_path = pm_r.stdout.strip().splitlines()[0].strip() if pm_r.stdout.strip() else ""

    ce_r = adb_shell_root(adb, serial, f"stat -c '%u %g %i %F %C' {CE_DIR} 2>/dev/null")
    de_r = adb_shell_root(adb, serial, f"stat -c '%u %g %i %F %C' {DE_DIR} 2>/dev/null")
    ce = parse_stat_line(ce_r.stdout.strip().splitlines()[0]) if ce_r.stdout.strip() else None
    de = parse_stat_line(de_r.stdout.strip().splitlines()[0]) if de_r.stdout.strip() else None

    kids_r = adb_shell_root(adb, serial, f"find {DE_DIR} -maxdepth 1 -exec stat -c '%C %n' {{}} + 2>/dev/null")
    wrong_entries: list[str] = []
    total_entries = 0
    for line in kids_r.stdout.splitlines():
        parts = line.strip().split(maxsplit=1)
        if len(parts) == 2:
            total_entries += 1
            ctx, path = parts[0], parts[1]
            if ctx != EXPECTED_CE_CTX:
                wrong_entries.append(f"{ctx} {path}")

    de_inode = de[2] if de else ""
    avc_filter = f"priv_app_36.*app_data_file|ino={de_inode}\\b" if de_inode else "priv_app_36.*app_data_file"
    avc_r = adb_shell_root(adb, serial, f"dmesg | grep -E '{avc_filter}' | tail -n 5")
    avc_lines = [l for l in avc_r.stdout.splitlines() if l.strip()]

    return {
        "pm_path": pm_path,
        "ce": ce,
        "de": de,
        "total_entries": total_entries,
        "wrong_entries": wrong_entries,
        "avc_lines": avc_lines,
    }


def validate_safe_to_relabel(state: dict[str, object]) -> None:
    pm_path = str(state["pm_path"])
    if not pm_path.startswith(PRIVAPP_PREFIX):
        raise SystemExit(f"REFUSE: {PKG} pm path {pm_path!r} does not start with {PRIVAPP_PREFIX!r}")
    ce = state["ce"]
    de = state["de"]
    if ce is None or de is None:
        raise SystemExit("REFUSE: missing CE or DE directory metadata")
    ce_uid, _, _, ce_type, ce_ctx = ce
    de_uid, _, _, de_type, _de_ctx = de
    if ce_type != "directory":
        raise SystemExit(f"REFUSE: CE_DIR is not a directory ({ce_type!r})")
    if de_type != "directory":
        raise SystemExit(f"REFUSE: DE_DIR is not a real directory ({de_type!r}; refusing symlink/special file)")
    if ce_ctx != EXPECTED_CE_CTX:
        raise SystemExit(f"REFUSE: CE_DIR context {ce_ctx!r} != expected {EXPECTED_CE_CTX!r}")
    if de_uid != ce_uid:
        raise SystemExit(f"REFUSE: DE_DIR uid {de_uid} != CE_DIR uid {ce_uid}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--adb", default=default_adb(), help="Path to adb binary")
    ap.add_argument("--serial", default=None, help="Target device serial")
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="Strictly read-only SELinux/UID/inode check")
    mode.add_argument("--apply", action="store_true", help=f"Opt-in relabel of {DE_DIR} (requires {CONFIRM_FLAG})")
    ap.add_argument(CONFIRM_FLAG, dest="confirm", action="store_true", help="Explicit confirmation flag required for --apply")
    args = ap.parse_args(argv)

    if args.apply and not args.confirm:
        raise SystemExit(f"REFUSE: --apply requires explicit confirmation flag {CONFIRM_FLAG}")

    state = inspect_state(args.adb, args.serial)
    ce = state["ce"]
    de = state["de"]
    wrong = list(state["wrong_entries"])
    total = int(state["total_entries"])
    avcs = list(state["avc_lines"])

    print(f"=== {PKG} DE SELinux Diagnostic ({'read-only' if args.check else 'apply'}) ===")
    print(f"  pm path : {state['pm_path']}")
    print(f"  CE_DIR  : {ce}")
    print(f"  DE_DIR  : {de}")
    print(f"  DE depth-1 entries mismatched: {len(wrong)}/{total} (expected {EXPECTED_CE_CTX})")
    for line in wrong[:15]:
        print(f"    MISMATCH: {line}")
    if avcs:
        print(f"  dmesg AVC hits (last {len(avcs)}):")
        for line in avcs:
            print(f"    {line}")
    else:
        print("  dmesg AVC hits: 0")

    if args.check:
        return 0

    validate_safe_to_relabel(state)
    if not wrong:
        print("  [OK] DE_DIR and all depth-1 entries already have the expected privapp_data_file label.")
        return 0

    print(f"  [APPLY] chcon -R {EXPECTED_CE_CTX} {DE_DIR}")
    rc = adb_shell_root(args.adb, args.serial, f"chcon -R {EXPECTED_CE_CTX} {DE_DIR}")
    if rc.returncode != 0:
        raise SystemExit(f"ERROR: chcon failed (rc={rc.returncode}): {rc.stderr.strip()}")

    after = inspect_state(args.adb, args.serial)
    after_wrong = list(after["wrong_entries"])
    if after_wrong:
        raise SystemExit(f"ERROR: {len(after_wrong)} entries still mismatched after chcon: {after_wrong[:5]}")
    # Also verify full recursive tree has zero app_data_file entries left.
    rem_r = adb_shell_root(args.adb, args.serial, f"find {DE_DIR} -exec stat -c '%C %n' {{}} + | grep -v '^{EXPECTED_CE_CTX} ' | head -n 5")
    rem_lines = [l for l in rem_r.stdout.splitlines() if l.strip()]
    if rem_lines:
        raise SystemExit(f"ERROR: recursive check found mismatched entries: {rem_lines}")
    print(f"  [DONE] Verified 0 remaining mismatched labels under {DE_DIR} (data, UID/GID, login & downloads preserved).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
