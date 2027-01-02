#!/usr/bin/env python3
"""Patch AServiceManager_waitForService BL call sites in arm64 QSPM libs to `mov x0, #0`.

Writes in-place to preserve SELinux xattrs and inode metadata. Supports --check mode.
"""
import hashlib
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import patch_sf_waits as elfmod  # noqa: E402

MOV_X0_ZERO = struct.pack("<I", 0xD2800000)


def process(path: Path, check_only: bool) -> bool:
    data = bytearray(path.read_bytes())
    elf = elfmod.ELF(data)
    # ELF-03: distinguish 0 PLT matches (clean) from >1 / malformed PLT (error).
    plt_hits = elf.plt.get("AServiceManager_waitForService", [])
    if not plt_hits:
        print(f"  qspm {path.name}: no AServiceManager_waitForService PLT entry (already clean)")
        return True
    if len(plt_hits) > 1:
        raise ValueError(f"qspm {path.name}: expected 1 AServiceManager_waitForService PLT entry, found {len(plt_hits)}: {plt_hits}")
    wait = plt_hits[0]
    text = elf.section(".text")
    waits = [pc for pc, w in elf.code(text) if elfmod.branch_target(w, pc, True) == wait]
    if not waits:
        print(f"  qspm {path.name}: 0 waitForService call sites remaining (OK)")
        return True
    if check_only:
        print(f"  qspm {path.name}: {len(waits)} unpatched waitForService call sites!")
        return False
    for pc in waits:
        off = elf.fileoff(pc)
        data[off : off + 4] = MOV_X0_ZERO
    with open(path, "r+b") as f:
        f.write(data)
        f.truncate()
    print(
        f"  qspm {path.name}: patched {len(waits)} site(s) "
        f"({', '.join(hex(x) for x in waits)}) -> mov x0,#0; md5={hashlib.md5(data).hexdigest()}"
    )
    return True


def main() -> None:
    args = sys.argv[1:]
    check_only = False
    if "--check" in args:
        check_only = True
        args.remove("--check")
    if not args:
        raise SystemExit("Usage: patch_qspm_waits.py [--check] <lib1.so> [lib2.so ...]")
    ok = True
    for a in args:
        p = Path(a)
        if not p.is_file():
            # AUDIT-01: fail loudly when an explicit target library path is missing.
            print(f"  ERROR: qspm library not found: {p}", file=sys.stderr)
            ok = False
            continue
        if not process(p, check_only):
            ok = False
    if not ok:
        raise SystemExit(1)
    print("patch_qspm_waits: PASS")


if __name__ == "__main__":
    main()
