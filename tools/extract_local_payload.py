#!/usr/bin/env python3
"""Extract selected partitions from a local Android OTA zip containing an uncompressed payload.bin."""
import bz2
import hashlib
import lzma
import struct
import sys
import tempfile
import zipfile
from pathlib import Path

WANT_DEFAULT = [
    "dtbo",
    "vbmeta",
    "vbmeta_system",
    "vendor_boot",
    "odm",
    "vendor_dlkm",
    "vendor",
    "product",
]


def read_varint(buf: bytes, idx: int):
    val = 0
    shift = 0
    while True:
        b = buf[idx]
        idx += 1
        val |= (b & 0x7F) << shift
        if not (b & 0x80):
            return val, idx
        shift += 7


def parse_proto(buf: bytes):
    i = 0
    fields = {}
    n = len(buf)
    while i < n:
        tag, i = read_varint(buf, i)
        fn, wt = tag >> 3, tag & 7
        if wt == 0:
            v, i = read_varint(buf, i)
        elif wt == 1:
            v = buf[i : i + 8]
            i += 8
        elif wt == 5:
            v = buf[i : i + 4]
            i += 4
        elif wt == 2:
            ln, i = read_varint(buf, i)
            v = buf[i : i + ln]
            i += ln
        else:
            raise ValueError(f"Unsupported protobuf wire type {wt} for field {fn}")
        fields.setdefault(fn, []).append(v)
    return fields


def locate_stored_entry_offset(zf_path: Path, entry_name: str) -> tuple[int, int]:
    with zipfile.ZipFile(zf_path, "r") as zf:
        info = zf.getinfo(entry_name)
        if info.compress_type != zipfile.ZIP_STORED:
            raise ValueError(f"{entry_name} is compressed ({info.compress_type}), expected ZIP_STORED")
        header_off = info.header_offset
        expected_size = info.file_size
    with open(zf_path, "rb") as f:
        f.seek(header_off)
        lhdr = f.read(30)
        sig, _, _, _, _, _, _, _, _, name_len, extra_len = struct.unpack("<IHHHHHIIIHH", lhdr)
        if sig != 0x04034B50:
            raise ValueError(f"Bad local file header signature: {sig:#x}")
        data_off = header_off + 30 + name_len + extra_len
    return data_off, expected_size


def extract_partitions(zip_path: Path, out_dir: Path, targets: list[str]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    payload_off, payload_size = locate_stored_entry_offset(zip_path, "payload.bin")
    print(f"payload.bin offset={payload_off}, size={payload_size:,}")

    with open(zip_path, "rb") as f:
        if payload_size < 24:
            raise ValueError("Truncated payload header")
        f.seek(payload_off)
        magic = f.read(4)
        if magic != b"CrAU":
            raise ValueError(f"Invalid payload magic: {magic!r}")
        ver, manifest_len = struct.unpack(">QQ", f.read(16))
        if ver != 2:
            raise ValueError(f"Expected payload version 2, got {ver}")
        sig_len = struct.unpack(">I", f.read(4))[0]
        if 24 + manifest_len + sig_len > payload_size:
            raise ValueError("Payload metadata extends beyond payload.bin")
        manifest_raw = f.read(manifest_len)
        data_base = payload_off + 24 + manifest_len + sig_len

        top = parse_proto(manifest_raw)
        block_size = top.get(3, [4096])[0]
        if not isinstance(block_size, int) or block_size <= 0:
            raise ValueError("Invalid payload block size")
        print(f"CrAU v{ver}, block_size={block_size}, manifest_len={manifest_len:,}, sig_len={sig_len}")

        parts = {}
        for praw in top.get(13, []):
            pm = parse_proto(praw)
            pname = pm[1][0].decode("utf-8")
            parts[pname] = pm

        for pname in targets:
            if pname not in parts:
                raise KeyError(f"Partition '{pname}' not found in payload.bin! Available: {list(parts)}")
            pm = parts[pname]
            new_info = parse_proto(pm[7][0])
            expected_sz = new_info[1][0]
            expected_hash = new_info.get(2, [None])[0]
            if not isinstance(expected_hash, bytes) or len(expected_hash) != 32:
                raise ValueError(f"Missing or invalid SHA-256 for {pname}")
            if not pname or pname in (".", "..") or any(c in pname for c in "/\\:"):
                raise ValueError(f"Invalid partition name: {pname!r}")
            out_name = "vendor_boot_raw.img" if pname == "vendor_boot" else f"{pname}.img"
            out_path = out_dir / out_name

            with tempfile.TemporaryDirectory(dir=out_dir) as staging:
                pending = Path(staging) / out_name
                with pending.open("w+b") as out_f:
                    out_f.truncate(expected_sz)
                    for op_raw in pm.get(8, []):
                        op = parse_proto(op_raw)
                        otype = op[1][0]
                        if otype == 2:  # MOVE
                            raise ValueError(f"MOVE requires a source image for {pname}")
                        if otype not in (0, 1, 6, 8):
                            raise ValueError(f"Unsupported InstallOperation type {otype} in {pname}")
                        extents = []
                        for raw_extent in op.get(6, []):
                            extent = parse_proto(raw_extent)
                            offset = extent[1][0] * block_size
                            length = extent[2][0] * block_size
                            if not length or offset + length > expected_sz:
                                raise ValueError(f"Destination extent out of bounds in {pname}")
                            extents.append((offset, length))
                        if not extents:
                            raise ValueError(f"Missing destination extents in {pname}")
                        d_off, d_len = op.get(2, [0])[0], op.get(3, [0])[0]
                        if otype == 6:  # ZERO
                            if d_len:
                                raise ValueError(f"Unexpected data for ZERO in {pname}")
                            zeroes = bytes(1 << 20)
                            for offset, length in extents:
                                out_f.seek(offset)
                                while length:
                                    size = min(length, len(zeroes))
                                    out_f.write(zeroes[:size])
                                    length -= size
                            continue
                        if data_base + d_off + d_len > payload_off + payload_size:
                            raise ValueError(f"Operation data out of bounds in {pname}")
                        f.seek(data_base + d_off)
                        raw = f.read(d_len)
                        if len(raw) != d_len:
                            raise IOError(f"Short read for {pname} op offset {d_off}")
                        if otype == 1:  # REPLACE_BZ
                            decoded = bz2.decompress(raw)
                        elif otype == 8:  # REPLACE_XZ
                            decoded = lzma.decompress(raw)
                        else:  # REPLACE
                            decoded = raw
                        if len(decoded) != sum(length for _, length in extents):
                            raise ValueError(f"Decoded length does not match destination in {pname}")
                        pos = 0
                        for offset, length in extents:
                            out_f.seek(offset)
                            out_f.write(decoded[pos : pos + length])
                            pos += length
                    out_f.seek(0)
                    if hashlib.file_digest(out_f, "sha256").digest() != expected_hash:
                        raise ValueError(f"Partition SHA-256 mismatch for {pname}")
                pending.replace(out_path)
            print(f"  EXTRACTED {out_name:22s}: {expected_sz:>13,d} bytes (SHA-256 PASS)")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: extract_local_payload.py <ota.zip> <out_dir> [part1 part2 ...]")
        raise SystemExit(2)
    targets = sys.argv[3:] if len(sys.argv) > 3 else WANT_DEFAULT
    extract_partitions(Path(sys.argv[1]), Path(sys.argv[2]), targets)
