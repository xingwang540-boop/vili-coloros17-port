#!/usr/bin/env python3
"""Patch ColorOS 17 oplus-telephony-common.jar so 5G/LTE signal bars use standard AOSP level.

In OplusSignalStrengthStandard.getSignalStrengthLevel(SignalStrength, boolean):
  +00a: sget-boolean v1, OplusFeature->OPLUS_FEATURE_JP_SIGNAL_STRENGTH:Z
  +00e: if-eqz v1, +02a    (38 01 0e 00) -> NOP (00 00 00 00)
  +012: invoke-virtual ss.getLevel() -> setOemLevel(lvl, lvl); return

Bypasses OPPO's CN01 NSA/smooth signal override that zeroes out oemLevel when
vendor RIL lacks OPPO proprietary extensions on Xiaomi vili (SM8350).

Writes in-place preserving inode/owner/mode/security.selinux xattrs and 4-byte
aligns uncompressed dex entries.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dexmethod as dm  # noqa: E402

CLS = "Lcom/oplus/internal/telephony/OplusSignalStrengthStandard;"
NAME = "getSignalStrengthLevel"
PROTO = "(Landroid/telephony/SignalStrength;Z)V"
OLD_BRANCH = bytes.fromhex("38010e00")  # if-eqz v1, +02a
NEW_NOP = bytes.fromhex("00000000")     # nop; nop


def main() -> None:
    args = sys.argv[1:]
    check_only = False
    if "--check" in args:
        check_only = True
        args.remove("--check")
    if len(args) != 1:
        raise SystemExit("Usage: patch_oplus_telephony.py [--check] <oplus-telephony-common.jar>")

    jar = Path(args[0])
    found = list(dm.hits(str(jar), CLS, NAME, PROTO))
    if len(found) != 1:
        raise SystemExit(f"ERROR: {CLS}.{NAME}{PROTO}: expected 1 match, found {len(found)}")
    dex_name, d, off, size, _ = found[0]
    code = d[off : off + size]
    if size < 0x16 or code[0x0A] != 0x63 or code[0x12:0x14] != bytes.fromhex("6e10"):
        raise SystemExit(
            f"ERROR: unexpected bytecode layout in {NAME} ({dex_name}): {code[:0x20].hex()}"
        )

    branch = code[0x0E:0x12]
    if branch == NEW_NOP:
        print(f"  getSignalStrengthLevel: already patched ({dex_name})")
        print("patch_oplus_telephony: PASS")
        return
    if branch != OLD_BRANCH:
        raise SystemExit(
            f"ERROR: unexpected branch at +0x0e in {NAME} ({dex_name}): {branch.hex()} (expected {OLD_BRANCH.hex()})"
        )
    if check_only:
        print(f"  getSignalStrengthLevel: NOT patched ({dex_name})")
        raise SystemExit(1)

    b = bytearray(d)
    b[off + 0x0E : off + 0x12] = NEW_NOP
    dm.fix_header(b)
    dm.rewrite(str(jar), {dex_name: bytes(b)})
    print(f"  getSignalStrengthLevel: patched JP_SIGNAL_STRENGTH branch -> NOP ({dex_name})")
    print("patch_oplus_telephony: PASS")


if __name__ == "__main__":
    main()
