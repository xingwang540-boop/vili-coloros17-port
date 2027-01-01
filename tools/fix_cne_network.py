#!/usr/bin/env python3
"""BUG-11: check CNE access, or save/restore this device's restricted-network list.

The product boot hook and this ADB tool use the same shell implementation.
Revert before swapping ROMs. A ROM with the hook will reapply it at boot.
"""
import argparse
import json
from pathlib import Path
import shlex
import subprocess
import sys

SCRIPT = Path(__file__).resolve().parents[1] / "init" / "vili_cne_network.sh"
KEY = "uids_allowed_on_restricted_networks"


def run(serial, *args):
    command = shlex.join(["/system/bin/sh", "-s", "--", *args])
    return subprocess.check_output(
        ["adb", "-s", serial, "shell", "-T", command],
        input=SCRIPT.read_bytes(), timeout=20,
    ).decode().rstrip("\r\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial", required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="read-only, 1 if both grant and UID entry absent")
    mode.add_argument("--apply", type=Path, metavar="BACKUP")
    mode.add_argument("--rollback", type=Path, metavar="BACKUP")
    args = parser.parse_args()
    serial = args.serial
    uid, before, grant = run(serial, "--inspect").split(":")
    present = uid in before.split(";")
    print(f"CNE / IWlan / CACertService UID {uid}, listed={present}, package grant={grant}")
    if args.rollback:
        saved = json.loads(args.rollback.read_text(encoding="utf-8"))
        if (saved["serial"], saved["uid"], saved["key"]) != (serial, uid, KEY):
            raise ValueError("Backup device, UID or setting mismatch")
        run(serial, "--rollback", uid, saved["before"])
        print("Previous value verified")
    elif args.apply and not present and grant == "missing":
        with args.apply.open("x", encoding="utf-8") as f:
            json.dump(dict(serial=serial, uid=uid, key=KEY, before=before), f)
        run(serial, "--apply", f"{uid}:{before}")
        if uid not in run(serial, "--inspect").split(":")[1].split(";"):
            raise ValueError("UID not added, check existing package permissions")
        print("UID added and verified")
    return 0 if args.apply or args.rollback or present or grant != "missing" else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as exc:
        sys.exit(f"ERROR: {exc}")
