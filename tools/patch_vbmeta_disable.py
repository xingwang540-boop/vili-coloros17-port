#!/usr/bin/env python3
"""Disable AVB verity & verification flags (flags = 3) in vbmeta image(s)."""
import struct
import sys
from pathlib import Path

AVB_FLAGS_OFF = 120
AVB_DISABLE_BOTH = 3  # AVB_VBMETA_IMAGE_FLAGS_HASHTREE_DISABLED (1) | VERIFICATION_DISABLED (2)


def patch_vbmeta(path: Path) -> None:
    data = bytearray(path.read_bytes())
    if data[:4] != b"AVB0":
        raise ValueError(f"{path}: invalid AVB0 magic: {data[:4]!r}")
    old_flags = struct.unpack_from(">I", data, AVB_FLAGS_OFF)[0]
    struct.pack_into(">I", data, AVB_FLAGS_OFF, AVB_DISABLE_BOTH)
    verify_flags = struct.unpack_from(">I", data, AVB_FLAGS_OFF)[0]
    if verify_flags != AVB_DISABLE_BOTH:
        raise ValueError(f"{path}: flag verification failed ({verify_flags})")
    path.write_bytes(data)
    print(f"Patched {path.name}: flags {old_flags} -> {verify_flags} (AVB0, {len(data):,} bytes, PASS)")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: patch_vbmeta_disable.py <vbmeta.img> [vbmeta_system.img ...]")
        raise SystemExit(2)
    for arg in sys.argv[1:]:
        patch_vbmeta(Path(arg))
