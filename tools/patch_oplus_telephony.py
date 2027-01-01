#!/usr/bin/env python3
"""Patch ColorOS 17 oplus-telephony-common.jar so 5G/LTE signal bars use standard AOSP level.

1. OplusSignalStrengthStandard.getSignalStrengthLevel(SignalStrength, boolean):
     +00a: sget-boolean v1, OplusFeature->OPLUS_FEATURE_JP_SIGNAL_STRENGTH:Z
     +00e (byte 0x0e): if-eqz v1, +02a    (38 01 0e 00) -> NOP (00 00 00 00)
     +012: invoke-virtual ss.getLevel() -> setOemLevel(lvl, lvl); return

2. OplusServiceStateTrackerImpl.onSignalStrengthResultExt(AsyncResult, SignalStrength):Z
     +04d (byte 0x9a): sget-boolean v0, ...
     +04f (byte 0x9e): const/4 v2, 0
     +050 (byte 0xa0): if-eqz v0, +0x11 -> +0x61  (38 00 11 00) -> goto +0x11; nop (28 11 00 00)
     +061 (byte 0xc2): return v2 (false)
   Unconditionally bypasses OplusSignalSmooth.fixSignalStrength(), which otherwise runs every 10s
   and resets mOEMLevel_0/1 to 0 on Xiaomi vili (SM8350).

3. OplusRadioAidl.registerForOplusRadioServiceCallback()V:
     +000: const-string v0, string@XXXX (1a 00 XX XX) -> return-void; nop (0e 00 00 00)
   Prevents uncaught SecurityException when querying absent vendor.oplus.hardware.radio.IRadioStable
   from crashing OplusTelephonyFactoryImpl.<init>() with InvocationTargetException.

4. OplusRadioAidl.initOplusRadio()V:
     +000: const-string v0, string@XXXX (before monitor-enter) -> return-void; nop
   Skips dead lookup of absent vendor.oplus.hardware.radio.IRadioStable/OplusRadio* service.

Writes in-place preserving inode/owner/mode/security.selinux xattrs and 4-byte
aligns uncompressed dex entries.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dexmethod as dm  # noqa: E402

CLS_STD = "Lcom/oplus/internal/telephony/OplusSignalStrengthStandard;"
NAME_STD = "getSignalStrengthLevel"
PROTO_STD = "(Landroid/telephony/SignalStrength;Z)V"
OLD_BRANCH = bytes.fromhex("38010e00")  # if-eqz v1, +02a
NEW_NOP = bytes.fromhex("00000000")     # nop; nop

CLS_SST = "Lcom/oplus/internal/telephony/OplusServiceStateTrackerImpl;"
NAME_SST = "onSignalStrengthResultExt"
PROTO_SST = "(Landroid/os/AsyncResult;Landroid/telephony/SignalStrength;)Z"
OLD_SMOOTH_BRANCH = bytes.fromhex("38001100")  # +0x50 (byte 0xa0): if-eqz v0, +0x11 -> +0x61
NEW_SMOOTH_GOTO = bytes.fromhex("28110000")    # +0x50 (byte 0xa0): goto +0x11 -> +0x61; nop

CLS_RADIO_AIDL = "Lcom/oplus/internal/telephony/OplusRadioAidl;"
NAME_REG_CB = "registerForOplusRadioServiceCallback"
NAME_INIT_RADIO = "initOplusRadio"
PROTO_VOID = "()V"
OLD_CONST_STRING = bytes.fromhex("1a00")
NEW_RETURN_VOID_NOP = bytes.fromhex("0e000000")
# Fix 4 overwrote only the first code unit, leaving the string index as bytecode.
LEGACY_VOID_STUBS = {
    NAME_REG_CB: bytes.fromhex("0e005d7b"),
    NAME_INIT_RADIO: bytes.fromhex("0e00b44c"),
}


def _patch_std(jar: Path, check_only: bool) -> bool:
    found = list(dm.hits(str(jar), CLS_STD, NAME_STD, PROTO_STD))
    if len(found) != 1:
        raise SystemExit(f"ERROR: {CLS_STD}.{NAME_STD}{PROTO_STD}: expected 1 match, found {len(found)}")
    dex_name, d, off, size, _ = found[0]
    code = d[off : off + size]
    if size < 0x16 or code[0x0A] != 0x63 or code[0x12:0x14] != bytes.fromhex("6e10"):
        raise SystemExit(
            f"ERROR: unexpected bytecode layout in {NAME_STD} ({dex_name}): {code[:0x20].hex()}"
        )
    branch = code[0x0E:0x12]
    if branch == NEW_NOP:
        print(f"  {NAME_STD}: already patched ({dex_name})")
        return True
    if branch != OLD_BRANCH:
        raise SystemExit(
            f"ERROR: unexpected branch at +0x0e in {NAME_STD} ({dex_name}): {branch.hex()} (expected {OLD_BRANCH.hex()})"
        )
    if check_only:
        print(f"  {NAME_STD}: NOT patched ({dex_name})")
        return False
    b = bytearray(d)
    b[off + 0x0E : off + 0x12] = NEW_NOP
    dm.fix_header(b)
    dm.rewrite(str(jar), {dex_name: bytes(b)})
    print(f"  {NAME_STD}: patched JP_SIGNAL_STRENGTH branch -> NOP ({dex_name})")
    return True


def _patch_smooth_bypass(jar: Path, check_only: bool) -> bool:
    found = list(dm.hits(str(jar), CLS_SST, NAME_SST, PROTO_SST))
    if len(found) != 1:
        raise SystemExit(f"ERROR: {CLS_SST}.{NAME_SST}{PROTO_SST}: expected 1 match, found {len(found)}")
    dex_name, d, off, size, _ = found[0]
    code = d[off : off + size]
    if (
        size < 0xC4
        or code[0x9A:0x9C] != bytes.fromhex("6300")
        or code[0x9E:0xA0] != bytes.fromhex("1202")
        or code[0xC2:0xC4] != bytes.fromhex("0f02")
    ):
        raise SystemExit(
            f"ERROR: unexpected bytecode layout in {NAME_SST} ({dex_name}): "
            f"size={size:#x} 9a={code[0x9a:0x9c].hex()} 9e={code[0x9e:0xa0].hex()} c2={code[0xc2:0xc4].hex()}"
        )
    branch = code[0xA0:0xA4]
    if branch == NEW_SMOOTH_GOTO:
        print(f"  {NAME_SST}: already patched ({dex_name})")
        return True
    if branch != OLD_SMOOTH_BRANCH:
        raise SystemExit(
            f"ERROR: unexpected branch at byte 0xa0 (+0x50) in {NAME_SST} ({dex_name}): "
            f"{branch.hex()} (expected {OLD_SMOOTH_BRANCH.hex()})"
        )
    if check_only:
        print(f"  {NAME_SST}: NOT patched ({dex_name})")
        return False
    b = bytearray(d)
    b[off + 0xA0 : off + 0xA4] = NEW_SMOOTH_GOTO
    dm.fix_header(b)
    dm.rewrite(str(jar), {dex_name: bytes(b)})
    print(f"  {NAME_SST}: patched OplusSignalSmooth branch -> goto +0x11 ({dex_name})")
    return True


def _patch_void_stub(jar: Path, cls: str, name: str, check_only: bool) -> bool:
    found = list(dm.hits(str(jar), cls, name, PROTO_VOID))
    if len(found) != 1:
        raise SystemExit(f"ERROR: {cls}.{name}{PROTO_VOID}: expected 1 match, found {len(found)}")
    dex_name, d, off, size, _ = found[0]
    code = d[off : off + size]
    if size < len(NEW_RETURN_VOID_NOP):
        raise SystemExit(f"ERROR: {name} too small ({size} bytes)")
    prologue = code[:len(NEW_RETURN_VOID_NOP)]
    if prologue == NEW_RETURN_VOID_NOP:
        print(f"  {name}: already patched ({dex_name})")
        return True
    legacy_stub = prologue == LEGACY_VOID_STUBS[name]
    if not legacy_stub and not prologue.startswith(OLD_CONST_STRING):
        raise SystemExit(f"ERROR: unexpected prologue in {name} ({dex_name}): {prologue.hex()}")
    if check_only:
        print(f"  {name}: {'legacy stub leaves a string index' if legacy_stub else 'NOT patched'} ({dex_name})")
        return False
    b = bytearray(d)
    b[off : off + len(NEW_RETURN_VOID_NOP)] = NEW_RETURN_VOID_NOP
    dm.fix_header(b)
    dm.rewrite(str(jar), {dex_name: bytes(b)})
    print(f"  {name}: patched full prologue -> return-void; nop ({dex_name})")
    return True


def _patch_radio_aidl_cb(jar: Path, check_only: bool) -> bool:
    return _patch_void_stub(jar, CLS_RADIO_AIDL, NAME_REG_CB, check_only)


def _patch_radio_aidl_init(jar: Path, check_only: bool) -> bool:
    return _patch_void_stub(jar, CLS_RADIO_AIDL, NAME_INIT_RADIO, check_only)


def main() -> None:
    args = sys.argv[1:]
    check_only = False
    if "--check" in args:
        check_only = True
        args.remove("--check")
    if len(args) != 1:
        raise SystemExit("Usage: patch_oplus_telephony.py [--check] <oplus-telephony-common.jar>")

    jar = Path(args[0])
    ok1 = _patch_std(jar, check_only)
    ok2 = _patch_smooth_bypass(jar, check_only)
    ok3 = _patch_radio_aidl_cb(jar, check_only)
    ok4 = _patch_radio_aidl_init(jar, check_only)
    if not (ok1 and ok2 and ok3 and ok4):
        raise SystemExit(1)
    print("patch_oplus_telephony: PASS")


if __name__ == "__main__":
    main()
