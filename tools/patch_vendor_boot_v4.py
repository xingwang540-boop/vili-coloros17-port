#!/usr/bin/env python3
"""Patch vili vendor_boot.img (VNDRBOOT header v4, multi-fragment ramdisk).

1. Removes avb / avb=... / avb_keys=... flags from logical partitions
   (system, system_ext, product, vendor, vendor_dlkm, odm) in:
   - first_stage_ramdisk/fstab.default (Fragment 0 & Fragment 1)
   - system/etc/recovery.fstab (Fragment 1)
2. Enables adb debugging in prop.default (Fragment 1) for safe first-boot recovery/diagnostics.
3. Rebuilds contiguous gzipped CPIO fragments, updates vendor_ramdisk_table sizes/offsets,
   keeps DTB and bootconfig byte-for-byte intact, and re-parses the output image to verify.
"""
import gzip
import re
import struct
import sys
from pathlib import Path

MAX_VENDOR_BOOT_SIZE = 100663296  # 96 MiB
LOGICAL_PARTS = {"system", "system_ext", "product", "vendor", "vendor_dlkm", "odm"}


def page_align(n: int, ps: int) -> int:
    return ((n + ps - 1) // ps) * ps


def page_pad(b: bytes, ps: int) -> bytes:
    rem = len(b) % ps
    return b if rem == 0 else b + b"\x00" * (ps - rem)


def pad4(n: int) -> int:
    return (n + 3) & ~3


def strip_avb_flags(flags: str) -> str:
    kept = []
    for tok in flags.split(","):
        tok = tok.strip()
        if not tok:
            continue
        if tok == "avb" or tok.startswith("avb=") or tok.startswith("avb_keys="):
            continue
        kept.append(tok)
    return ",".join(kept)


def patch_fstab(content: bytes) -> tuple[bytes, int]:
    lines = content.decode("utf-8").splitlines(keepends=True)
    out = []
    changed = 0
    for line in lines:
        stripped = line.lstrip()
        if stripped and not stripped.startswith("#"):
            parts = line.rstrip("\r\n").split()
            if len(parts) >= 5 and parts[0] in LOGICAL_PARTS:
                old_flags = parts[4]
                new_flags = strip_avb_flags(old_flags)
                if new_flags != old_flags:
                    nl = "\r\n" if line.endswith("\r\n") else ("\n" if line.endswith("\n") else "")
                    line = line[: line.rfind(old_flags)] + new_flags + nl
                    changed += 1
        out.append(line)
    return "".join(out).encode("utf-8"), changed


def patch_prop_default(content: bytes) -> tuple[bytes, int]:
    text = content.decode("utf-8", errors="ignore")
    edits = 0
    for key, val in [("ro.adb.secure", "0"), ("ro.secure", "0"), ("ro.debuggable", "1")]:
        new_text, n = re.subn(rf"^{re.escape(key)}=.*$", f"{key}={val}", text, flags=re.M)
        if n > 0:
            text = new_text
            edits += n
        else:
            if not text.endswith("\n"):
                text += "\n"
            text += f"{key}={val}\n"
            edits += 1
    return text.encode("utf-8"), edits


def patch_cpio(raw_cpio: bytes, frag_idx: int) -> tuple[bytes, int, int]:
    out = bytearray()
    pos = 0
    fstabs_patched = 0
    props_patched = 0
    while pos < len(raw_cpio):
        if raw_cpio[pos : pos + 6] != b"070701":
            raise ValueError(f"Fragment {frag_idx}: bad CPIO magic at {pos}: {raw_cpio[pos:pos+6]!r}")
        hdr = bytearray(raw_cpio[pos : pos + 110])
        fsize = int(hdr[54:62], 16)
        nsize = int(hdr[94:102], 16)
        name_bytes = raw_cpio[pos + 110 : pos + 110 + nsize]
        name = name_bytes[:-1].decode("utf-8", errors="ignore")
        ds = pad4(pos + 110 + nsize)
        fdata = raw_cpio[ds : ds + fsize]
        next_pos = pad4(ds + fsize)

        if name in ("first_stage_ramdisk/fstab.default", "system/etc/recovery.fstab"):
            fdata, nchg = patch_fstab(fdata)
            hdr[54:62] = f"{len(fdata):08X}".encode("ascii")
            fstabs_patched += 1
            print(f"  frag[{frag_idx}] patched {name}: {nchg} logical line(s) stripped of avb")
        elif name == "prop.default":
            fdata, nchg = patch_prop_default(fdata)
            hdr[54:62] = f"{len(fdata):08X}".encode("ascii")
            props_patched += nchg
            print(f"  frag[{frag_idx}] patched {name}: {nchg} debug prop(s) set")

        out += hdr
        out += name_bytes
        while len(out) % 4 != 0:
            out.append(0)
        out += fdata
        while len(out) % 4 != 0:
            out.append(0)

        if name == "TRAILER!!!":
            break
        pos = next_pos
    return bytes(out), fstabs_patched, props_patched


def verify_output(path: Path) -> None:
    d = path.read_bytes()
    magic, hver, psize, kaddr, raddr, vrsize = struct.unpack("<8s5I", d[:28])
    assert magic == b"VNDRBOOT" and hver == 4, f"Bad magic/ver: {magic} v{hver}"
    hdr_sz, dtb_sz, dtb_addr, tbl_sz, tbl_num, entsz, bootcfg_sz = struct.unpack("<IIQIIII", d[2096:2128])
    assert tbl_num == 2
    rd_off = page_align(hdr_sz, psize)
    dtb_off = rd_off + page_align(vrsize, psize)
    tbl_off = dtb_off + page_align(dtb_sz, psize)
    assert d[dtb_off : dtb_off + 4] == b"\xd0\x0d\xfe\xed", "DTB magic corrupted!"

    fstab_checked = 0
    for idx in range(tbl_num):
        e = d[tbl_off + idx * entsz : tbl_off + (idx + 1) * entsz]
        rsz, roff, rtype = struct.unpack("<3I", e[:12])
        raw_cpio = gzip.decompress(d[rd_off + roff : rd_off + roff + rsz])
        pos = 0
        while pos < len(raw_cpio):
            assert raw_cpio[pos : pos + 6] == b"070701"
            fsz = int(raw_cpio[pos + 54 : pos + 62], 16)
            nsz = int(raw_cpio[pos + 94 : pos + 102], 16)
            nm = raw_cpio[pos + 110 : pos + 110 + nsz - 1].decode("utf-8", "ignore")
            ds = pad4(pos + 110 + nsz)
            fd = raw_cpio[ds : ds + fsz]
            pos = pad4(ds + fsz)
            if nm in ("first_stage_ramdisk/fstab.default", "system/etc/recovery.fstab"):
                for ln in fd.decode("utf-8").splitlines():
                    s = ln.strip()
                    if s and not s.startswith("#"):
                        cols = s.split()
                        if cols[0] in LOGICAL_PARTS:
                            assert "avb" not in cols[4], f"AVB flag still present in frag[{idx}] {nm}: {s}"
                fstab_checked += 1
            if nm == "TRAILER!!!":
                break
    assert fstab_checked == 3, f"Expected 3 verified fstab files, got {fstab_checked}"
    print(f"  VERIFIED output vendor_boot.img v4: {len(d):,} bytes, DTB OK, {fstab_checked}/3 fstabs clean (NO avb)")


def main(src: Path, dst: Path) -> None:
    data = src.read_bytes()
    magic, hver, psize, kaddr, raddr, vrsize = struct.unpack("<8s5I", data[:28])
    if magic != b"VNDRBOOT" or hver != 4:
        raise ValueError(f"Expected VNDRBOOT v4, got {magic!r} v{hver}")
    hdr_sz, dtb_sz, dtb_addr, tbl_sz, tbl_num, entsz, bootcfg_sz = struct.unpack("<IIQIIII", data[2096:2128])
    if tbl_num != 2 or entsz != 108:
        raise ValueError(f"Unexpected v4 ramdisk table: num={tbl_num}, entsz={entsz}")

    rd_off = page_align(hdr_sz, psize)
    dtb_off = rd_off + page_align(vrsize, psize)
    tbl_off = dtb_off + page_align(dtb_sz, psize)
    bootcfg_off = tbl_off + page_align(tbl_sz, psize)

    dtb = data[dtb_off : dtb_off + dtb_sz]
    if dtb[:4] != b"\xd0\x0d\xfe\xed":
        raise ValueError("Source DTB magic mismatch")
    bootcfg = data[bootcfg_off : bootcfg_off + bootcfg_sz] if bootcfg_sz else b""

    new_tbl = bytearray(data[tbl_off : tbl_off + tbl_sz])
    new_frags = []
    cur_off = 0
    total_fstabs = 0
    for idx in range(tbl_num):
        e_off = idx * entsz
        rsz, roff, rtype = struct.unpack_from("<3I", new_tbl, e_off)
        raw_gz = data[rd_off + roff : rd_off + roff + rsz]
        raw_cpio = gzip.decompress(raw_gz)
        patched_cpio, nf, np_cnt = patch_cpio(raw_cpio, idx)
        total_fstabs += nf
        new_gz = gzip.compress(patched_cpio, compresslevel=6, mtime=0)
        struct.pack_into("<II", new_tbl, e_off, len(new_gz), cur_off)
        print(f"  frag[{idx}] gzip: {rsz:,} -> {len(new_gz):,} bytes (off={cur_off:,}, type={rtype})")
        new_frags.append(new_gz)
        cur_off += len(new_gz)

    if total_fstabs != 3:
        raise ValueError(f"Expected 3 patched fstabs across both fragments, got {total_fstabs}")

    new_vr = b"".join(new_frags)
    new_hdr = bytearray(page_pad(data[:hdr_sz], psize))
    struct.pack_into("<I", new_hdr, 24, len(new_vr))

    out_img = (
        bytes(new_hdr)
        + page_pad(new_vr, psize)
        + page_pad(dtb, psize)
        + page_pad(bytes(new_tbl), psize)
        + (page_pad(bootcfg, psize) if bootcfg else b"")
    )
    if len(out_img) > MAX_VENDOR_BOOT_SIZE:
        raise ValueError(f"Patched vendor_boot ({len(out_img):,}) exceeds 96 MiB limit ({MAX_VENDOR_BOOT_SIZE:,})")

    dst.write_bytes(out_img)
    verify_output(dst)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("Usage: patch_vendor_boot_v4.py <in_vendor_boot.img> <out_vendor_boot.img>")
        raise SystemExit(2)
    main(Path(sys.argv[1]), Path(sys.argv[2]))
