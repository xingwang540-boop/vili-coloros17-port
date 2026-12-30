#!/usr/bin/env python3
"""Extract selected partitions from a local Android OTA zip containing an uncompressed payload.bin."""
import bz2
import lzma
import struct
import sys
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
        f.seek(payload_off)
        magic = f.read(4)
        if magic != b"CrAU":
            raise ValueError(f"Invalid payload magic: {magic!r}")
        ver, manifest_len = struct.unpack(">QQ", f.read(16))
        if ver != 2:
            raise ValueError(f"Expected payload version 2, got {ver}")
        sig_len = struct.unpack(">I", f.read(4))[0]
        manifest_raw = f.read(manifest_len)
        data_base = payload_off + 24 + manifest_len + sig_len

        top = parse_proto(manifest_raw)
        block_size = top.get(3, [4096])[0]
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
            out_name = "vendor_boot_raw.img" if pname == "vendor_boot" else f"{pname}.img"
            out_path = out_dir / out_name

            with open(out_path, "wb") as out_f:
                out_f.truncate(expected_sz)
                for op_raw in pm.get(8, []):
                    op = parse_proto(op_raw)
                    otype = op[1][0]
                    d_off = op.get(2, [0])[0]
                    d_len = op.get(3, [0])[0]
                    exts = [parse_proto(e) for e in op.get(6, [])]
                    total_ext_bytes = sum(e[2][0] * block_size for e in exts)

                    if otype == 2:  # ZERO
                        dec = b"\x00" * total_ext_bytes
                    else:
                        f.seek(data_base + d_off)
                        raw = f.read(d_len)
                        if len(raw) != d_len:
                            raise IOError(f"Short read for {pname} op offset {d_off}")
                        if otype == 0:  # REPLACE
                            dec = raw
                        elif otype == 1:  # REPLACE_BZ
                            dec = bz2.decompress(raw)
                        elif otype == 8:  # REPLACE_XZ
                            dec = lzma.decompress(raw)
                        else:
                            raise ValueError(f"Unsupported InstallOperation type {otype} in {pname}")

                    pos = 0
                    for e in exts:
                        sb = e[1][0]
                        nb = e[2][0]
                        nbytes = nb * block_size
                        chunk = dec[pos : pos + nbytes]
                        if len(chunk) != nbytes:
                            raise ValueError(f"Chunk length mismatch in {pname}: got {len(chunk)} vs {nbytes}")
                        pos += nbytes
                        write_off = sb * block_size
                        if write_off + len(chunk) > expected_sz:
                            chunk = chunk[: expected_sz - write_off]
                        out_f.seek(write_off)
                        out_f.write(chunk)

            actual_sz = out_path.stat().st_size
            if actual_sz != expected_sz:
                raise ValueError(f"Size mismatch for {pname}: {actual_sz} != {expected_sz}")
            print(f"  EXTRACTED {out_name:22s}: {actual_sz:>13,d} bytes (PASS)")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: extract_local_payload.py <ota.zip> <out_dir> [part1 part2 ...]")
        raise SystemExit(2)
    targets = sys.argv[3:] if len(sys.argv) > 3 else WANT_DEFAULT
    extract_partitions(Path(sys.argv[1]), Path(sys.argv[2]), targets)
