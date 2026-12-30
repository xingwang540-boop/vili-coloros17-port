#!/usr/bin/env python3
"""Patch only init_uts_ns.name.release in vili boot.img v4 from 5.4.302-qgki -> 5.10.302-qgki.

Android 17 NetBpfLoad refuses kernels reporting < 5.10, while VERMAGIC_STRING stays 5.4.302-qgki
so any 5.4.x kernel modules remain fully compatible and os_ver header stays intact.
"""
import struct
import sys
from pathlib import Path

PAGE_SIZE = 4096
OLD_REL = b"5.4.302-qgki"
NEW_REL = b"5.10.302-qgki"


def patch_boot(src: Path, dst: Path) -> None:
    data = bytearray(src.read_bytes())
    if data[:8] != b"ANDROID!":
        raise ValueError("Invalid boot image magic")
    ksize, rsize, os_ver, hdr_size = struct.unpack_from("<4I", data, 8)
    hver = struct.unpack_from("<I", data, 40)[0]
    if hver != 4:
        raise ValueError(f"Expected boot header v4, got v{hver}")
    if data[PAGE_SIZE + 56 : PAGE_SIZE + 60] != b"ARM\x64":
        raise ValueError("Kernel does not have ARM64 magic")

    kernel = memoryview(data)[PAGE_SIZE : PAGE_SIZE + ksize]
    pat = b"Linux" + b"\x00" * 60 + b"(none)" + b"\x00" * 59 + OLD_REL + b"\x00"
    kbytes = bytes(kernel)
    hits = []
    pos = kbytes.find(pat)
    while pos != -1:
        hits.append(pos)
        pos = kbytes.find(pat, pos + 1)

    if len(hits) != 1:
        raise ValueError(f"Expected exact 1 init_uts_ns match, found {len(hits)}: {hits}")

    uts_off = hits[0]
    rel_off = PAGE_SIZE + uts_off + 130
    cur_rel_slot = bytes(data[rel_off : rel_off + 65])
    if not cur_rel_slot.startswith(OLD_REL + b"\x00"):
        raise ValueError(f"Unexpected release slot: {cur_rel_slot!r}")

    new_slot = NEW_REL + b"\x00" * (65 - len(NEW_REL))
    data[rel_off : rel_off + 65] = new_slot

    # Verify post-conditions
    vermagic_hits = bytes(data[PAGE_SIZE : PAGE_SIZE + ksize]).count(b"5.4.302-qgki SMP preempt")
    if vermagic_hits < 1:
        raise ValueError("VERMAGIC_STRING unexpectedly missing after patch!")
    if bytes(data[rel_off : rel_off + 65]).split(b"\x00", 1)[0] != NEW_REL:
        raise ValueError("Release spoof verification failed!")

    dst.write_bytes(data)
    print(f"Patched boot.img: {dst}")
    print(f"  header_ver      = v{hver}, os_ver = {os_ver:#x}, ksize = {ksize:,}, rsize = {rsize:,}")
    print(f"  init_uts_ns     = kernel+{uts_off:#x} (release {OLD_REL.decode()} -> {NEW_REL.decode()})")
    print(f"  VERMAGIC intact = {vermagic_hits} occurrence(s) of '5.4.302-qgki SMP preempt'")
    print(f"  total size      = {len(data):,} bytes (PASS)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("Usage: patch_boot_uname.py <in_boot.img> <out_boot.img>")
        raise SystemExit(2)
    patch_boot(Path(sys.argv[1]), Path(sys.argv[2]))
