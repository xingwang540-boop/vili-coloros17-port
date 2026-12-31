#!/usr/bin/env python3
"""Patch OplusPerformanceController::initHal() to immediately return false (0) in-place.

Eliminates synchronous 5-second binder lookup waits for the absent OnePlus
`vendor.oplus.hardware.performance.IPerformance/default` HAL across 32-bit
(`mediaserver` / About Phone & enroll guide videos) and 64-bit (`surfaceflinger` /
`audioserver`) shared libraries.

Writes in-place (`r+b`) to preserve inode/owner/mode/security.selinux xattrs and
removes matching `.fsv_meta` fs-verity metadata files.

Usage:
    python3 tools/patch_oplus_perf_waits.py [--check] [--min-patched N] <partition_root_dir>
"""
import os
import struct
import sys
from pathlib import Path

TARGET_SYM = b"_ZN6vendor5oplus8hardware11performance26OplusPerformanceController7initHalEv"

STUB_ARM64 = bytes.fromhex("00008052c0035fd6")  # mov w0, #0; ret
STUB_THUMB = bytes.fromhex("00207047")          # movs r0, #0; bx lr
STUB_ARM32 = bytes.fromhex("0000a0e31eff2fe1")  # mov r0, #0; bx lr

SHT_DYNSYM = 11
PT_LOAD = 1
EM_ARM = 40
EM_AARCH64 = 183


def find_defined_symbol_patch(data: bytes) -> tuple[int, bytes, str] | None:
    """Return (file_off, stub_bytes, arch_desc) if TARGET_SYM is defined in .dynsym, else None."""
    if len(data) < 64 or data[:4] != b"\x7fELF" or data[5] != 1:
        return None
    ei_class = data[4]
    e_machine = struct.unpack_from("<H", data, 18)[0]

    if ei_class == 2:
        if e_machine != EM_AARCH64:
            return None
        e_phoff, e_shoff = struct.unpack_from("<QQ", data, 32)
        e_phentsize, e_phnum, e_shentsize, e_shnum = struct.unpack_from("<HHHH", data, 54)
        phdrs = []
        for i in range(e_phnum):
            p_type, _p_flags, p_offset, p_vaddr, _p_paddr, p_filesz = struct.unpack_from(
                "<IIQQQQ", data, e_phoff + i * e_phentsize
            )
            if p_type == PT_LOAD:
                phdrs.append((p_vaddr, p_filesz, p_offset))
        shdrs = []
        for i in range(e_shnum):
            sh_name, sh_type, _flags, _addr, sh_offset, sh_size, sh_link, _info, _align, sh_entsize = (
                struct.unpack_from("<IIQQQQIIQQ", data, e_shoff + i * e_shentsize)
            )
            shdrs.append((sh_type, sh_offset, sh_size, sh_link, sh_entsize))

        for sh_type, sh_offset, sh_size, sh_link, sh_entsize in shdrs:
            if sh_type != SHT_DYNSYM:
                continue
            _, str_off, str_size, _, _ = shdrs[sh_link]
            strtab = data[str_off : str_off + str_size]
            entsz = sh_entsize or 24
            for off in range(sh_offset, sh_offset + sh_size, entsz):
                st_name, _st_info, _st_other, st_shndx, st_value, st_size = struct.unpack_from(
                    "<IBBHQQ", data, off
                )
                if st_shndx == 0:
                    continue
                end = strtab.find(b"\x00", st_name)
                if end == -1 or strtab[st_name:end] != TARGET_SYM:
                    continue
                if st_size != 0 and st_size < len(STUB_ARM64):
                    raise ValueError(f"ARM64 initHal too small ({st_size}B)")
                for p_vaddr, p_filesz, p_offset in phdrs:
                    if p_vaddr <= st_value and st_value + len(STUB_ARM64) <= p_vaddr + p_filesz:
                        return p_offset + (st_value - p_vaddr), STUB_ARM64, "aarch64"
                raise ValueError(f"ARM64 vaddr {st_value:#x} not inside any PT_LOAD")
        return None

    if ei_class == 1:
        if e_machine != EM_ARM:
            return None
        e_phoff, e_shoff = struct.unpack_from("<II", data, 28)
        e_phentsize, e_phnum, e_shentsize, e_shnum = struct.unpack_from("<HHHH", data, 42)
        phdrs = []
        for i in range(e_phnum):
            p_type, p_offset, p_vaddr, _p_paddr, p_filesz = struct.unpack_from(
                "<IIIII", data, e_phoff + i * e_phentsize
            )
            if p_type == PT_LOAD:
                phdrs.append((p_vaddr, p_filesz, p_offset))
        shdrs = []
        for i in range(e_shnum):
            sh_name, sh_type, _flags, _addr, sh_offset, sh_size, sh_link, _info, _align, sh_entsize = (
                struct.unpack_from("<IIIIIIIIII", data, e_shoff + i * e_shentsize)
            )
            shdrs.append((sh_type, sh_offset, sh_size, sh_link, sh_entsize))

        for sh_type, sh_offset, sh_size, sh_link, sh_entsize in shdrs:
            if sh_type != SHT_DYNSYM:
                continue
            _, str_off, str_size, _, _ = shdrs[sh_link]
            strtab = data[str_off : str_off + str_size]
            entsz = sh_entsize or 16
            for off in range(sh_offset, sh_offset + sh_size, entsz):
                st_name, st_value, st_size, _st_info, _st_other, st_shndx = struct.unpack_from(
                    "<IIIBBH", data, off
                )
                if st_shndx == 0:
                    continue
                end = strtab.find(b"\x00", st_name)
                if end == -1 or strtab[st_name:end] != TARGET_SYM:
                    continue
                if st_value & 1:
                    vaddr = st_value & ~1
                    stub = STUB_THUMB
                    arch = "thumb2"
                else:
                    vaddr = st_value
                    stub = STUB_ARM32
                    arch = "arm32"
                if st_size != 0 and st_size < len(stub):
                    raise ValueError(f"{arch} initHal too small ({st_size}B)")
                for p_vaddr, p_filesz, p_offset in phdrs:
                    if p_vaddr <= vaddr and vaddr + len(stub) <= p_vaddr + p_filesz:
                        return p_offset + (vaddr - p_vaddr), stub, arch
                raise ValueError(f"{arch} vaddr {vaddr:#x} not inside any PT_LOAD")
        return None

    return None


def main() -> None:
    args = sys.argv[1:]
    check_only = False
    min_patched: int | None = None
    while args and args[0].startswith("--"):
        opt = args.pop(0)
        if opt == "--check":
            check_only = True
        elif opt == "--min-patched":
            if not args:
                raise SystemExit("ERROR: --min-patched requires an integer argument")
            min_patched = int(args.pop(0))
        else:
            raise SystemExit(f"ERROR: Unknown option: {opt}")
    if len(args) != 1:
        raise SystemExit("Usage: patch_oplus_perf_waits.py [--check] [--min-patched N] <partition_root_dir>")

    root = Path(args[0])
    if min_patched is None:
        min_patched = 4 if root.name == "system" else 0

    verified = 0
    failed = 0
    for sub in ("lib", "lib64"):
        sub_dir = root / sub
        if not sub_dir.is_dir():
            continue
        for dp, _dns, fns in os.walk(sub_dir):
            for fn in sorted(fns):
                if not fn.endswith(".so"):
                    continue
                so_path = Path(dp) / fn
                if os.path.islink(so_path):
                    continue
                data = so_path.read_bytes()
                if TARGET_SYM not in data:
                    continue
                found = find_defined_symbol_patch(data)
                if found is None:
                    continue
                file_off, stub, arch = found
                rel = so_path.relative_to(root)
                fsv_meta = Path(str(so_path) + ".fsv_meta")
                is_patched = data[file_off : file_off + len(stub)] == stub
                if check_only:
                    if not is_patched:
                        print(f"  [FAIL] {rel} ({arch} @ {file_off:#x}): NOT patched")
                        failed += 1
                    elif fsv_meta.exists():
                        print(f"  [FAIL] {rel}: stale {fsv_meta.name} exists")
                        failed += 1
                    else:
                        print(f"  [OK] {rel} ({arch} @ {file_off:#x})")
                        verified += 1
                else:
                    if is_patched:
                        print(f"  {rel} ({arch} @ {file_off:#x}): already patched")
                    else:
                        with open(so_path, "r+b") as f:
                            f.seek(file_off)
                            f.write(stub)
                        print(f"  {rel} ({arch} @ {file_off:#x}): patched initHal -> return 0")
                    if fsv_meta.exists():
                        fsv_meta.unlink()
                        print(f"  - removed {fsv_meta.name}")
                    verified += 1

    if failed:
        raise SystemExit(f"patch_oplus_perf_waits: FAIL ({failed} unpatched/stale entries in {root})")
    if verified < min_patched:
        raise SystemExit(
            f"patch_oplus_perf_waits: FAIL (found {verified} defined initHal targets in {root}, expected >= {min_patched})"
        )
    print(f"patch_oplus_perf_waits ({root.name}): PASS ({verified} targets verified)")


if __name__ == "__main__":
    main()
