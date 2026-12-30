#!/usr/bin/env python3
"""Wrap /init in Android boot.img (v3 or v4) ramdisk with static init_klog (/init -> /init.real)."""
import gzip
import struct
import sys
from pathlib import Path


def pad4(n: int) -> int:
    return (n + 3) & ~3


def page_pad(b: bytes, ps: int = 4096) -> bytes:
    rem = len(b) % ps
    return b if rem == 0 else b + b"\x00" * (ps - rem)


def make_cpio_entry(name: str, data: bytes, mode: int = 0o100750, ino: int = 9999) -> bytes:
    nb = name.encode("ascii") + b"\x00"
    hdr = (
        f"070701{ino:08X}{mode:08X}{0:08X}{0:08X}{1:08X}{0:08X}"
        f"{len(data):08X}{0:08X}{0:08X}{0:08X}{0:08X}{len(nb):08X}{0:08X}"
    ).encode("ascii")
    out = bytearray(hdr + nb)
    while len(out) % 4 != 0:
        out.append(0)
    out += data
    while len(out) % 4 != 0:
        out.append(0)
    return bytes(out)


def main(boot_in: str, wrapper_bin: str, boot_out: str) -> None:
    d = Path(boot_in).read_bytes()
    magic, ksize, rsize = struct.unpack_from("<8s2I", d, 0)
    hver = struct.unpack_from("<I", d, 40)[0]
    assert magic == b"ANDROID!", f"Bad boot magic: {magic!r}"
    assert hver in (3, 4), f"Expected boot header v3/v4, got v{hver}"
    sig_sz = struct.unpack_from("<I", d, 1580)[0] if hver >= 4 else 0
    assert sig_sz == 0, f"Unexpected non-zero v4 signature_size={sig_sz}"

    ps = 4096
    roff = ps + ((ksize + ps - 1) // ps) * ps
    raw = gzip.decompress(d[roff : roff + rsize])
    wrapper = Path(wrapper_bin).read_bytes()

    out_cpio = bytearray()
    pos = 0
    found_init = False
    while pos < len(raw):
        assert raw[pos : pos + 6] == b"070701", f"Bad CPIO magic at {pos}"
        hdr = bytearray(raw[pos : pos + 110])
        mode = int(hdr[14:22], 16)
        fsize = int(hdr[54:62], 16)
        nsize = int(hdr[94:102], 16)
        nb = raw[pos + 110 : pos + 110 + nsize]
        name = nb[:-1].decode("utf-8", "ignore")
        ds = pad4(pos + 110 + nsize)
        fdata = raw[ds : ds + fsize]
        next_pos = pad4(ds + fsize)

        if name == "TRAILER!!!":
            assert found_init, "No /init entry found in boot ramdisk!"
            out_cpio += make_cpio_entry("init", wrapper, mode=0o100750, ino=88888)
            out_cpio += raw[pos:next_pos]
            break
        elif name == "init":
            found_init = True
            out_cpio += make_cpio_entry("init.real", fdata, mode=mode, ino=77777)
        else:
            out_cpio += raw[pos:next_pos]
        pos = next_pos

    new_rd = gzip.compress(bytes(out_cpio), compresslevel=6, mtime=0)
    new_hdr = bytearray(d[:ps])
    struct.pack_into("<I", new_hdr, 12, len(new_rd))

    kernel = d[ps : ps + ksize]
    out_img = bytes(new_hdr) + page_pad(kernel, ps) + page_pad(new_rd, ps)
    Path(boot_out).write_bytes(out_img)
    print(f"Wrote {boot_out}: {len(out_img):,} bytes (boot v{hver}, ramdisk {rsize:,} -> {len(new_rd):,})")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit("Usage: wrap_boot_klog.py <boot_in.img> <init_klog_bin> <boot_out.img>")
    main(sys.argv[1], sys.argv[2], sys.argv[3])
