#!/usr/bin/env python3
"""Patch libcsextimpl.so sendExtRegister/sendExtUnRegister to immediately return 0 in-place.

Eliminates the 312x100ms synchronous retry loop in cameraserver looking up the absent
OnePlus `vendor.oplus.hardware.sendextcamcmd.ISendExtCamCmdService/default` HAL, which
caused a 15-second system_server_pre_watchdog freeze in WindowManagerService.main() on
every boot.

Writes in-place (`r+b`) to preserve inode/owner/mode/security.selinux xattrs and
removes matching `.fsv_meta` fs-verity metadata file.

Usage:
    python3 tools/patch_camera_ext_waits.py [--check] <path/to/libcsextimpl.so>
"""
import struct
import sys
from pathlib import Path

TARGET_SYMS = (
    b"_ZN7android15sendExtRegisterEPNS_20CameraServiceExtImplE",
    b"_ZN7android17sendExtUnRegisterEPNS_20CameraServiceExtImplE",
)

# BTI-safe AArch64 return-0 stub: bti c; mov x0, #0; ret
STUB_ARM64 = bytes.fromhex("5f2403d5000080d2c0035fd6")

SHT_DYNSYM = 11
PT_LOAD = 1
EM_AARCH64 = 183


def find_target_offsets(data: bytes) -> dict[bytes, int]:
    """Return {sym_name: file_off} for all defined TARGET_SYMS in an ELF64 AArch64 .dynsym."""
    if len(data) < 64 or data[:4] != b"\x7fELF" or data[4] != 2 or data[5] != 1:
        raise SystemExit("ERROR: Expected ELF64 little-endian shared library")
    e_machine = struct.unpack_from("<H", data, 18)[0]
    if e_machine != EM_AARCH64:
        raise SystemExit(f"ERROR: Expected EM_AARCH64 ({EM_AARCH64}), got {e_machine}")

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
        _sh_name, sh_type, _flags, _addr, sh_offset, sh_size, sh_link, _info, _align, sh_entsize = (
            struct.unpack_from("<IIQQQQIIQQ", data, e_shoff + i * e_shentsize)
        )
        shdrs.append((sh_type, sh_offset, sh_size, sh_link, sh_entsize))

    found: dict[bytes, int] = {}
    targets_set = set(TARGET_SYMS)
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
            if end == -1:
                continue
            sym = strtab[st_name:end]
            if sym not in targets_set:
                continue
            if st_size != 0 and st_size < len(STUB_ARM64):
                raise SystemExit(f"ERROR: {sym.decode()} too small ({st_size}B < {len(STUB_ARM64)}B)")
            file_off = None
            for p_vaddr, p_filesz, p_offset in phdrs:
                if p_vaddr <= st_value and st_value + len(STUB_ARM64) <= p_vaddr + p_filesz:
                    file_off = p_offset + (st_value - p_vaddr)
                    break
            if file_off is None:
                raise SystemExit(f"ERROR: {sym.decode()} vaddr {st_value:#x} not inside any PT_LOAD")
            found[sym] = file_off

    missing = [s.decode() for s in TARGET_SYMS if s not in found]
    if missing:
        raise SystemExit(f"ERROR: Missing required defined symbol(s): {missing}")
    return found


def main() -> None:
    args = sys.argv[1:]
    check_only = False
    if "--check" in args:
        check_only = True
        args.remove("--check")
    if len(args) != 1:
        raise SystemExit("Usage: patch_camera_ext_waits.py [--check] <path/to/libcsextimpl.so>")

    so_path = Path(args[0])
    if not so_path.is_file():
        raise SystemExit(f"ERROR: File not found: {so_path}")

    data = so_path.read_bytes()
    offsets = find_target_offsets(data)
    fsv_meta = Path(str(so_path) + ".fsv_meta")

    failed = 0
    to_patch: list[tuple[bytes, int]] = []
    for sym in TARGET_SYMS:
        file_off = offsets[sym]
        is_patched = data[file_off : file_off + len(STUB_ARM64)] == STUB_ARM64
        if check_only:
            if not is_patched:
                print(f"  [FAIL] {sym.decode()} @ {file_off:#x}: NOT patched")
                failed += 1
            else:
                print(f"  [OK] {sym.decode()} @ {file_off:#x}")
        else:
            if is_patched:
                print(f"  {sym.decode()} @ {file_off:#x}: already patched")
            else:
                to_patch.append((sym, file_off))

    if check_only:
        if fsv_meta.exists():
            print(f"  [FAIL] stale {fsv_meta.name} exists")
            failed += 1
        if failed:
            raise SystemExit(f"patch_camera_ext_waits: FAIL ({failed} issue(s) in {so_path})")
        print(f"patch_camera_ext_waits ({so_path.name}): PASS")
        return

    if to_patch:
        with open(so_path, "r+b") as f:
            for sym, file_off in to_patch:
                f.seek(file_off)
                f.write(STUB_ARM64)
                print(f"  {sym.decode()} @ {file_off:#x}: patched -> bti c; mov x0,#0; ret")

    if fsv_meta.exists():
        fsv_meta.unlink()
        print(f"  - removed {fsv_meta.name}")

    print(f"patch_camera_ext_waits ({so_path.name}): PASS")


if __name__ == "__main__":
    main()
