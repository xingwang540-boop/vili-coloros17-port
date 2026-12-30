#!/usr/bin/env python3
"""Patch ColorOS services.jar so SoundTriggerModule.attachToHal() does not retry forever.

Tries xhf0713's exact byte-pattern patch first (NOPs isQcomPlatform/isMtkPlatform retry loop),
with fallback to AwHsR15's catch-block rethrow patch ("Failed to init SoundTriggerHal.").
Rewrites in-place preserving inode/owner/mode/SELinux xattrs and 4-byte aligns stored dex entries.
"""
import hashlib
import re
import shutil
import struct
import sys
import zipfile
import zlib
from pathlib import Path

PAT = re.compile(
    rb"\x71\x00..\x00\x00\x0a\x00(\x39\x00\x1c\x00)\x71\x00..\x00\x00\x0a\x00\x38\x00\x03\x00(\x28\x14)"
    rb"\x22\x00..\x22\x02..\x54\x53",
    re.S,
)
PAT_DONE = re.compile(
    rb"\x71\x00..\x00\x00\x0a\x00\x00\x00\x00\x00\x71\x00..\x00\x00\x0a\x00\x38\x00\x03\x00\x00\x00"
    rb"\x22\x00..\x22\x02..\x54\x53",
    re.S,
)

MSG = b"Failed to init SoundTriggerHal."
MOVE_EXC_V0 = bytes([0x0D, 0x00])
CONST_STRING_V2 = bytes([0x1A, 0x02])
INVOKE_STATIC_3 = bytes([0x71, 0x30])
THROW_V0_NOP = bytes([0x27, 0x00, 0x00, 0x00])


def fix_dex(d: bytearray) -> bytes:
    d[12:32] = hashlib.sha1(d[32:]).digest()
    d[8:12] = struct.pack("<I", zlib.adler32(d[12:]) & 0xFFFFFFFF)
    return bytes(d)


def uleb(b: bytes, o: int):
    r = s = 0
    while True:
        x = b[o]
        o += 1
        r |= (x & 0x7F) << s
        s += 7
        if x < 0x80:
            return r, o


def find_string_idx(dex: bytes, target: bytes):
    n, off = struct.unpack_from("<II", dex, 0x38)
    for i in range(n):
        d = struct.unpack_from("<I", dex, off + 4 * i)[0]
        _, p = uleb(dex, d)
        if dex[p : p + len(target) + 1] == target + b"\x00":
            return i
    return None


def main() -> None:
    args = sys.argv[1:]
    check_only = False
    if "--check" in args:
        check_only = True
        args.remove("--check")
    if len(args) != 1:
        raise SystemExit("Usage: patch_services_soundtrigger.py [--check] <services.jar>")

    jar = Path(args[0])
    zin = zipfile.ZipFile(jar, "r")
    entries = [(info, zin.read(info)) for info in zin.infolist()]
    zin.close()

    patched = {}
    already = False
    for info, raw in entries:
        if not re.fullmatch(r"classes\d*\.dex", info.filename):
            continue
        if b"soundtrigger_middleware/SoundTriggerModule;" not in raw:
            continue
        hits = list(PAT.finditer(raw))
        done = list(PAT_DONE.finditer(raw))
        if len(hits) + len(done) == 1:
            if done:
                print(f"  services.jar ({info.filename}): already patched (xhf0713 method)")
                already = True
                break
            if check_only:
                raise SystemExit(1)
            m = hits[0]
            d = bytearray(raw)
            d[m.start(1) : m.end(1)] = b"\x00\x00\x00\x00"
            d[m.start(2) : m.end(2)] = b"\x00\x00"
            patched[info.filename] = fix_dex(d)
            print(f"  services.jar ({info.filename}): patched SoundTrigger retry loop (xhf0713 method)")
            break

        # Fallback: AwHsR15 catch-rethrow method
        idx = find_string_idx(raw, MSG)
        if idx is not None and idx <= 0xFFFF:
            pat2 = MOVE_EXC_V0 + CONST_STRING_V2 + struct.pack("<H", idx) + INVOKE_STATIC_3
            pat2_done = MOVE_EXC_V0 + THROW_V0_NOP + INVOKE_STATIC_3
            h2 = [i for i in range(0, len(raw) - 8, 2) if raw[i : i + 8] == pat2]
            d2 = [i for i in range(0, len(raw) - 8, 2) if raw[i : i + 8] == pat2_done]
            if len(d2) == 1 and len(h2) == 0:
                print(f"  services.jar ({info.filename}): already patched (catch-rethrow method)")
                already = True
                break
            if len(h2) == 1:
                if check_only:
                    raise SystemExit(1)
                d = bytearray(raw)
                p = h2[0] + 2
                d[p : p + 4] = THROW_V0_NOP
                patched[info.filename] = fix_dex(d)
                print(f"  services.jar ({info.filename}): patched SoundTrigger catch->throw (AwHsR15 method)")
                break

    if not already and not patched:
        raise SystemExit("ERROR: SoundTriggerModule.attachToHal() pattern not found in services.jar!")

    if patched:
        tmp = jar.with_suffix(".jar.tmp")
        with open(tmp, "wb") as f:
            zout = zipfile.ZipFile(f, "w")
            for info, raw in entries:
                data = patched.get(info.filename, raw)
                zi = zipfile.ZipInfo(info.filename, info.date_time)
                zi.compress_type = info.compress_type
                zi.external_attr = info.external_attr
                zi.internal_attr = info.internal_attr
                zi.create_system = info.create_system
                if zi.compress_type == zipfile.ZIP_STORED:
                    hdr = f.tell() + 30 + len(info.filename.encode("utf-8"))
                    zi.extra = b"\x00" * ((4 - hdr % 4) % 4)
                zout.writestr(zi, data)
            zout.close()
        with open(jar, "r+b") as dst_f, open(tmp, "rb") as src_f:
            dst_f.truncate(0)
            shutil.copyfileobj(src_f, dst_f)
        tmp.unlink(missing_ok=True)
    print("patch_services_soundtrigger: PASS")


if __name__ == "__main__":
    main()
