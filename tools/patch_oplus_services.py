#!/usr/bin/env python3
"""Apply all 7 cross-vendor patches to ColorOS 17 oplus-services.jar in-place:

1. OplusEngineerFwService.getEngineerService():
   NOP `if-eqz isRootVersion()` so release builds never hang at boot phase 480 waiting on IEngineer.
2. OplusBatteryServiceFeature.getPsyBatteryNotify()I:
   Return 0 instead of -1 when OPPO charger HAL is absent (prevents false "电压异常" alert on Xiaomi 120W).
3. FingerprintServiceProviderExtImpl.getEnrollmentTotalTimes(I)I:
   Return -1 so ColorOS FingerprintEnrollProcessor auto-calibrates mEnrollmentSteps = remaining + 1 on touch #1
   (fixes Xiaomi fpc1541 side sensor whose enrollment count exceeds 20 steps).
4. OplusSideFingerprint.sendFingerprintCmdWithMonitor(ILjava/util/ArrayList;)I:
   Return 0 immediately instead of calling absent OPPO vendor HIDL@2.1 extension (prevents -1 / log spam on Xiaomi mfp-daemon).
5. OplusBatteryServiceFeature.ensureConnect()Z:
   Return false immediately when Oplus ICharger HAL is absent (eliminates 20k+ `getIChargerService fail` retries/log spam).
6. OplusBatteryService.getDataFromHalByOldInterface(J)V:
   Return immediately to stop 18x per-broadcast failed Oplus ICharger polls (`failed to get ICharger service` / `wirelessEnable is null`)
   while keeping standard Android BatteryService/IHealth and Xiaomi charging/thermal safety intact.
7. TheiaUtil.notePowerkeyProcessStagePoint(Ljava/lang/String;)V:
   Return immediately to stop ProjectManager NPE stack-trace storms on every PowerManagerService wakelock/sleep/doze call.

Writes in-place preserving owner/mode/SELinux xattrs and 4-byte aligns uncompressed dex entries.
"""
import hashlib
import os
import re
import shutil
import struct
import sys
import zipfile
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dexmethod as dm  # noqa: E402


def fix_dex_header(d: bytearray) -> None:
    d[12:32] = hashlib.sha1(d[32:]).digest()
    d[8:12] = struct.pack("<I", zlib.adler32(d[12:]) & 0xFFFFFFFF)


def patch_engineer(dex: bytes, check_only: bool) -> tuple[bytes, bool, str]:
    pat = rb"\x71\x00..\x00\x00\x0a\x00%s\x70\x10..\x03\x00\x62\x00"
    todo = [m.start() + 8 for m in re.finditer(pat % rb"\x38\x00\x0f\x00", dex, re.S)]
    done = [m.start() + 8 for m in re.finditer(pat % rb"\x00\x00\x00\x00", dex, re.S)]
    if len(todo) + len(done) != 1:
        raise ValueError(f"engineer branch: todo={len(todo)}, done={len(done)} (need total 1)")
    if done:
        return dex, True, f"engineer already patched at {done[0]:#x}"
    if check_only:
        return dex, False, "engineer NOT patched"
    b = bytearray(dex)
    b[todo[0] : todo[0] + 4] = b"\x00\x00\x00\x00"
    fix_dex_header(b)
    return bytes(b), True, f"engineer patched at {todo[0]:#x}"


def patch_battnotify_in_jar(jar: Path, check_only: bool) -> bool:
    cls, name, proto = "Lcom/android/server/OplusBatteryServiceFeature;", "getPsyBatteryNotify", "()I"
    old, new = bytes.fromhex("12f00f00"), bytes.fromhex("12000f00")
    found = list(dm.hits(str(jar), cls, name, proto))
    if len(found) != 1:
        raise ValueError(f"{cls}.{name}: expected 1 match, found {len(found)}")
    n, d, off, size, _ = found[0]
    code = d[off : off + size]
    pos = next((k for k in range(0, size, 2) if code[k : k + 4] in (old, new)), None)
    if pos is None:
        raise ValueError(f"getPsyBatteryNotify: no const/4 -1/0 return pattern in {code.hex()}")
    if d[off + pos : off + pos + 4] == new:
        print(f"  getPsyBatteryNotify: already patched ({n})")
        return True
    if check_only:
        print(f"  getPsyBatteryNotify: NOT patched ({n})")
        return False
    b = bytearray(d)
    b[off + pos : off + pos + 4] = new
    dm.fix_header(b)
    dm.rewrite(str(jar), {n: bytes(b)})
    print(f"  getPsyBatteryNotify: patched -1 -> 0 ({n})")
    return True


def patch_fpenroll_in_jar(jar: Path, check_only: bool) -> bool:
    cls = "Lcom/android/server/biometrics/sensors/fingerprint/aidl/FingerprintServiceProviderExtImpl;"
    name, proto = "getEnrollmentTotalTimes", "(I)I"
    new = bytes.fromhex("12f00f00000000000000")  # const/4 v0, -1; return v0; nop; nop; nop
    old_v1 = bytes.fromhex("130014000f0000000000")  # previous Fix 1/2 hardcoded 20
    found = list(dm.hits(str(jar), cls, name, proto))
    if len(found) != 1:
        raise ValueError(f"{cls}.{name}: expected 1 match, found {len(found)}")
    n, d, off, size, _ = found[0]
    code = d[off : off + size]
    if code.startswith(new):
        print(f"  getEnrollmentTotalTimes: already patched ({n})")
        return True
    if check_only:
        print(f"  getEnrollmentTotalTimes: NOT patched ({n})")
        return False
    if not ((code[0] == 0x1A and code[4] == 0x1B) or code.startswith(old_v1)):
        raise ValueError(f"getEnrollmentTotalTimes: unexpected prologue {code[:12].hex()}")
    b = bytearray(d)
    b[off : off + len(new)] = new
    dm.fix_header(b)
    dm.rewrite(str(jar), {n: bytes(b)})
    print(f"  getEnrollmentTotalTimes: patched -> -1 (auto-calibrate) ({n})")
    return True


def patch_sidefp_cmd_in_jar(jar: Path, check_only: bool) -> bool:
    cls = "Lcom/android/server/biometrics/sensors/fingerprint/wakeup/OplusSideFingerprint;"
    name, proto = "sendFingerprintCmdWithMonitor", "(ILjava/util/ArrayList;)I"
    new = bytes.fromhex("12000f00")  # const/4 v0, 0; return v0
    found = list(dm.hits(str(jar), cls, name, proto))
    if len(found) != 1:
        raise ValueError(f"{cls}.{name}: expected 1 match, found {len(found)}")
    n, d, off, size, _ = found[0]
    code = d[off : off + size]
    if code.startswith(new):
        print(f"  sendFingerprintCmdWithMonitor: already patched ({n})")
        return True
    if check_only:
        print(f"  sendFingerprintCmdWithMonitor: NOT patched ({n})")
        return False
    if size < len(new) or code[0] != 0x22:
        raise ValueError(f"sendFingerprintCmdWithMonitor: unexpected prologue {code[:8].hex()}")
    b = bytearray(d)
    b[off : off + len(new)] = new
    dm.fix_header(b)
    dm.rewrite(str(jar), {n: bytes(b)})
    print(f"  sendFingerprintCmdWithMonitor: patched -> return 0 ({n})")
    return True


def patch_icharger_connect_in_jar(jar: Path, check_only: bool) -> bool:
    cls, name, proto = "Lcom/android/server/OplusBatteryServiceFeature;", "ensureConnect", "()Z"
    new = bytes.fromhex("12000f00")  # const/4 v0, 0; return v0
    found = list(dm.hits(str(jar), cls, name, proto))
    if len(found) != 1:
        raise ValueError(f"{cls}.{name}: expected 1 match, found {len(found)}")
    n, d, off, size, _ = found[0]
    code = d[off : off + size]
    if code.startswith(new):
        print(f"  ensureConnect: already patched ({n})")
        return True
    if check_only:
        print(f"  ensureConnect: NOT patched ({n})")
        return False
    if size < 8 or code[0:2] != b"\x54\x10":
        raise ValueError(f"ensureConnect: unexpected prologue {code[:12].hex()}")
    b = bytearray(d)
    b[off : off + len(new)] = new
    dm.fix_header(b)
    dm.rewrite(str(jar), {n: bytes(b)})
    print(f"  ensureConnect: patched -> return false ({n})")
    return True


def patch_battery_old_hal_poll_in_jar(jar: Path, check_only: bool) -> bool:
    cls, name, proto = "Lcom/android/server/OplusBatteryService;", "getDataFromHalByOldInterface", "(J)V"
    ret_void = b"\x0e\x00"  # return-void
    found = list(dm.hits(str(jar), cls, name, proto))
    if len(found) != 1:
        raise ValueError(f"{cls}.{name}: expected 1 match, found {len(found)}")
    n, d, off, size, _ = found[0]
    code = d[off : off + size]
    if code.startswith(ret_void):
        print(f"  getDataFromHalByOldInterface: already patched ({n})")
        return True
    if check_only:
        print(f"  getDataFromHalByOldInterface: NOT patched ({n})")
        return False
    if size < 4 or code[0:2] != b"\x1a\x00":
        raise ValueError(f"getDataFromHalByOldInterface: unexpected prologue {code[:12].hex()}")
    b = bytearray(d)
    b[off : off + len(ret_void)] = ret_void
    dm.fix_header(b)
    dm.rewrite(str(jar), {n: bytes(b)})
    print(f"  getDataFromHalByOldInterface: patched -> return-void ({n})")
    return True


def patch_theia_powerkey_in_jar(jar: Path, check_only: bool) -> bool:
    cls, name, proto = "Lcom/android/server/theia/TheiaUtil;", "notePowerkeyProcessStagePoint", "(Ljava/lang/String;)V"
    ret_void = b"\x0e\x00"  # return-void
    expected_prologue = bytes.fromhex("39020300")  # if-nez v2, +3
    found = list(dm.hits(str(jar), cls, name, proto))
    if len(found) != 1:
        raise ValueError(f"{cls}.{name}: expected 1 match, found {len(found)}")
    n, d, off, size, _ = found[0]
    code = d[off : off + size]
    if code.startswith(ret_void):
        print(f"  notePowerkeyProcessStagePoint: already patched ({n})")
        return True
    if check_only:
        print(f"  notePowerkeyProcessStagePoint: NOT patched ({n})")
        return False
    if size < 8 or code[0:4] != expected_prologue:
        raise ValueError(f"notePowerkeyProcessStagePoint: unexpected prologue {code[:12].hex()}")
    b = bytearray(d)
    b[off : off + len(ret_void)] = ret_void
    dm.fix_header(b)
    dm.rewrite(str(jar), {n: bytes(b)})
    print(f"  notePowerkeyProcessStagePoint: patched -> return-void ({n})")
    return True


def main() -> None:
    args = sys.argv[1:]
    check_only = False
    if "--check" in args:
        check_only = True
        args.remove("--check")
    if len(args) != 1:
        raise SystemExit("Usage: patch_oplus_services.py [--check] <oplus-services.jar>")

    jar = Path(args[0])
    # 1. IEngineer patch (in classes.dex)
    zin = zipfile.ZipFile(jar, "r")
    cdex = zin.read("classes.dex")
    zin.close()
    new_cdex, ok_eng, msg = patch_engineer(cdex, check_only)
    print(f"  {msg}")
    if not ok_eng:
        raise SystemExit(1)
    if not check_only and new_cdex != cdex:
        dm.rewrite(str(jar), {"classes.dex": new_cdex})

    # 2. Battery notify patch
    if not patch_battnotify_in_jar(jar, check_only):
        raise SystemExit(1)

    # 3. Fingerprint enroll count patch
    if not patch_fpenroll_in_jar(jar, check_only):
        raise SystemExit(1)

    # 4. Side fingerprint OPPO vendor HAL cmd stub
    if not patch_sidefp_cmd_in_jar(jar, check_only):
        raise SystemExit(1)

    # 5. Oplus ICharger ensureConnect()Z short-circuit
    if not patch_icharger_connect_in_jar(jar, check_only):
        raise SystemExit(1)

    # 6. OplusBatteryService old HAL broadcast poll short-circuit
    if not patch_battery_old_hal_poll_in_jar(jar, check_only):
        raise SystemExit(1)

    # 7. TheiaUtil ProjectManager NPE storm short-circuit
    if not patch_theia_powerkey_in_jar(jar, check_only):
        raise SystemExit(1)

    print("patch_oplus_services: PASS")


if __name__ == "__main__":
    main()
