#!/usr/bin/env python3
"""Patch Xiaomi 11T Pro (vili, SM8350) vendor HALs for ColorOS 17 compatibility.

1. vendor/bin/hw/vendor.qti.hardware.display.composer-service:
   - Fix A (SET_LAYER_GENERIC_METADATA 0x040e0000): skip unsupported HWC2.4 generic
     metadata command instead of returning parsed=false and freezing/black-screening on wake.
     Uses verified md5 match for venus/SM8350 if identical; otherwise auto-locates the
     parseCommonCmd() dispatch tail in ELF64 .text.
   - Fix B (SetLayerPlaneAlpha clamp): clamp alpha to [0.0, 1.0] instead of returning
     BAD_PARAMETER on ColorOS animation overshoot.

2. vendor/lib{,64}/hw/audio.primary.*.so:
   - Short-circuit ultrasound_extn_set_parameters() to return 0 to prevent boot-time SIGSEGV
     in ultrasound_new_rx_usecase -> assign_devices+18.

All edits are written in-place ('r+b') to preserve owner, mode, SELinux xattrs, and capabilities.
Supports --check mode to verify patched binaries.
"""
import hashlib
import struct
import sys
from pathlib import Path

# Known venus & vili SM8350 verified offsets
VENUS_COMPOSER_MD5 = "908d7d9a1cc1ace3c2b93c3c4a7a8907"
VENUS_GENMETA_OFF = 0x296DC
VENUS_GENMETA_OLD = bytes.fromhex("c1050154")
VENUS_GENMETA_NEW = bytes.fromhex("a1050154")
VENUS_GENMETA_TARGET = (0x2B790, bytes.fromhex("34008052"))

# Verified via llvm-objdump -d on vili Infinity-X 4.2 vendor composer-service:
#   2919c: mov w8, #0x40d0000 ; cmp w1, w8 ; b.ne 0x2aae0 (epilogue with w0=0)
#   2aadc: mov w0, #0x1       ; (return true, falls into epilogue at 0x2aae0)
#   2aae0: ldr x8, [x26, #0x28] (TLS stack canary check -> ldp ... -> ret)
VILI_COMPOSER_MD5 = "f551e752b20f0214f2abc5ddf4c53311"
VILI_GENMETA_OFF = 0x291A4
VILI_GENMETA_OLD = bytes.fromhex("e1c90054")  # b.ne 0x2aae0
VILI_GENMETA_NEW = bytes.fromhex("c1c90054")  # b.ne 0x2aadc
VILI_GENMETA_TARGET = (0x2AADC, bytes.fromhex("20008052481740f9"))  # mov w0,#1 ; ldr x8,[x26,#0x28]

# SetLayerPlaneAlpha pattern (AArch64)
FCMP_S0_0 = 0x1E202008
MOV_W8_4 = 0x52800088
FMOV_S1_1 = 0x1E2E1001
FCMP_S0_S1 = 0x1E212000
MOV_W8_255F = 0x52A86FE8
MOV_W0_W8 = 0x2A0803E0
PLANEALPHA_NEW = [0x2F00E401, 0x1E216800, FMOV_S1_1, 0x1E217800, 0xD503201F, 0xD503201F]

# Function return-0 stubs
THUMB_RET0 = bytes.fromhex("00207047")                 # movs r0, #0; bx lr
ARM_RET0 = bytes.fromhex("0000a0e31eff2fe1")           # mov r0, #0; bx lr
AARCH64_RET0 = bytes.fromhex("00008052c0035fd6")       # mov w0, #0; ret


def signed(val: int, bits: int) -> int:
    return (val ^ (1 << (bits - 1))) - (1 << (bits - 1))


def bcond_decode(word: int, pc: int):
    if (word & 0xFF000010) != 0x54000000:
        return None
    imm = signed((word >> 5) & 0x7FFFF, 19)
    return (word & 0xF), pc + imm * 4


def bcond_encode(cond: int, pc: int, target: int) -> int:
    delta = target - pc
    assert delta % 4 == 0
    imm = delta // 4
    assert -(1 << 18) <= imm < (1 << 18)
    return 0x54000000 | ((imm & 0x7FFFF) << 5) | (cond & 0xF)


class SimpleELF:
    def __init__(self, data: bytes):
        self.d = data
        if data[:4] != b"\x7fELF":
            raise ValueError("Not an ELF file")
        self.cls = data[4]  # 1=ELF32, 2=ELF64
        self.endian = "<" if data[5] == 1 else ">"
        if self.cls == 2:
            self.e_machine = struct.unpack_from(self.endian + "H", data, 18)[0]
            e_phoff, e_shoff = struct.unpack_from(self.endian + "QQ", data, 32)
            _, _, e_phentsize, e_phnum, e_shentsize, e_shnum, e_shstrndx = struct.unpack_from(
                self.endian + "IHHHHHH", data, 48
            )
            sh_fmt = self.endian + "IIQQQQIIQQ"
            ph_fmt = self.endian + "IIQQQQQQ"
        else:
            self.e_machine = struct.unpack_from(self.endian + "H", data, 18)[0]
            e_phoff, e_shoff = struct.unpack_from(self.endian + "II", data, 28)
            _, _, e_phentsize, e_phnum, e_shentsize, e_shnum, e_shstrndx = struct.unpack_from(
                self.endian + "IHHHHHH", data, 36
            )
            sh_fmt = self.endian + "IIIIIIIIII"
            ph_fmt = self.endian + "IIIIIIII"

        self.loads = []
        for i in range(e_phnum):
            p = struct.unpack_from(ph_fmt, data, e_phoff + i * e_phentsize)
            if self.cls == 2:
                ptype, _, poff, pvaddr, _, pfilesz, _, _ = p
            else:
                ptype, poff, pvaddr, _, pfilesz, _, _, _ = p
            if ptype == 1:  # PT_LOAD
                self.loads.append((pvaddr, pfilesz, poff))

        raw_secs = [
            struct.unpack_from(sh_fmt, data, e_shoff + i * e_shentsize) for i in range(e_shnum)
        ]
        self._secs_raw = raw_secs
        shstr_off = raw_secs[e_shstrndx][4] if e_shstrndx < e_shnum else 0
        self.sections = {}
        for s in raw_secs:
            name = self._cstr(shstr_off + s[0])
            self.sections[name] = {
                "name": name,
                "type": s[1],
                "flags": s[2],
                "addr": s[3],
                "off": s[4],
                "size": s[5],
                "link": s[6],
                "entsize": s[9],
            }
        self._secs_list = list(self.sections.values())

    def _cstr(self, off: int) -> str:
        end = self.d.find(b"\x00", off)
        return self.d[off:end].decode("utf-8", "ignore")

    def va_to_off(self, va: int) -> int:
        for pvaddr, pfilesz, poff in self.loads:
            if pvaddr <= va < pvaddr + pfilesz:
                return poff + (va - pvaddr)
        raise ValueError(f"VA {va:#x} not in any PT_LOAD segment")

    def off_to_va(self, off: int) -> int:
        for pvaddr, pfilesz, poff in self.loads:
            if poff <= off < poff + pfilesz:
                return pvaddr + (off - poff)
        raise ValueError(f"File offset {off:#x} not in any PT_LOAD segment")

    def find_symbols(self, substr: str) -> list[tuple[str, int, int]]:
        hits = []
        for sname in (".dynsym", ".symtab"):
            sec = self.sections.get(sname)
            if not sec or sec["link"] >= len(self._secs_raw):
                continue
            str_off = self._secs_raw[sec["link"]][4]
            entsz = sec["entsize"] or (24 if self.cls == 2 else 16)
            for off in range(sec["off"], sec["off"] + sec["size"], entsz):
                if self.cls == 2:
                    st_name, st_info, _, st_shndx, st_value, st_size = struct.unpack_from(
                        self.endian + "IBBHQQ", self.d, off
                    )
                else:
                    st_name, st_value, st_size, st_info, _, st_shndx = struct.unpack_from(
                        self.endian + "IIIBBH", self.d, off
                    )
                if st_shndx == 0 or st_value == 0:
                    continue
                nm = self._cstr(str_off + st_name)
                if substr in nm:
                    hits.append((nm, st_value, st_size))
        return hits

    def _get_sec_off_by_idx(self, idx: int) -> int:
        # Rebuild exact indexed list from ELF header
        if self.cls == 2:
            e_shoff = struct.unpack_from(self.endian + "Q", self.d, 40)[0]
            e_shentsize = struct.unpack_from(self.endian + "H", self.d, 58)[0]
            return struct.unpack_from(self.endian + "Q", self.d, e_shoff + idx * e_shentsize + 24)[0]
        else:
            e_shoff = struct.unpack_from(self.endian + "I", self.d, 32)[0]
            e_shentsize = struct.unpack_from(self.endian + "H", self.d, 46)[0]
            return struct.unpack_from(self.endian + "I", self.d, e_shoff + idx * e_shentsize + 16)[0]


def patch_composer_genmeta(d: bytearray, elf: SimpleELF, check_only: bool) -> bool:
    md5 = hashlib.md5(d).hexdigest()
    # 1a. Exact verified SM8350 vili composer build (llvm-objdump verified)
    if md5 == VILI_COMPOSER_MD5:
        if d[VILI_GENMETA_OFF : VILI_GENMETA_OFF + 4] == VILI_GENMETA_OLD and \
           d[VILI_GENMETA_TARGET[0] : VILI_GENMETA_TARGET[0] + len(VILI_GENMETA_TARGET[1])] == VILI_GENMETA_TARGET[1]:
            if check_only:
                return False
            d[VILI_GENMETA_OFF : VILI_GENMETA_OFF + 4] = VILI_GENMETA_NEW
            print(f"  composer genmeta: matched verified vili MD5, patched 0x{VILI_GENMETA_OFF:x} b.ne 0x2aae0 -> 0x{VILI_GENMETA_TARGET[0]:x} (mov w0,#1; epilogue)")
            return True
    if len(d) > VILI_GENMETA_TARGET[0] + len(VILI_GENMETA_TARGET[1]) and \
       d[VILI_GENMETA_OFF : VILI_GENMETA_OFF + 4] == VILI_GENMETA_NEW and \
       d[VILI_GENMETA_TARGET[0] : VILI_GENMETA_TARGET[0] + len(VILI_GENMETA_TARGET[1])] == VILI_GENMETA_TARGET[1]:
        print("  composer genmeta: already patched (verified vili site)")
        return True

    # 1b. Exact verified SM8350 venus composer build
    if md5 == VENUS_COMPOSER_MD5:
        if d[VENUS_GENMETA_OFF : VENUS_GENMETA_OFF + 4] == VENUS_GENMETA_OLD and \
           d[VENUS_GENMETA_TARGET[0] : VENUS_GENMETA_TARGET[0] + 4] == VENUS_GENMETA_TARGET[1]:
            if check_only:
                return False
            d[VENUS_GENMETA_OFF : VENUS_GENMETA_OFF + 4] = VENUS_GENMETA_NEW
            print(f"  composer genmeta: matched venus MD5, patched 0x{VENUS_GENMETA_OFF:x} b.ne -> 0x{VENUS_GENMETA_TARGET[0]:x}")
            return True
    if len(d) > VENUS_GENMETA_TARGET[0] + 4 and \
       d[VENUS_GENMETA_OFF : VENUS_GENMETA_OFF + 4] == VENUS_GENMETA_NEW and \
       d[VENUS_GENMETA_TARGET[0] : VENUS_GENMETA_TARGET[0] + 4] == VENUS_GENMETA_TARGET[1]:
        print("  composer genmeta: already patched (venus site)")
        return True

    # 2. Generic AArch64 auto-locator for parseCommonCmd's SET_LAYER_GENERIC_METADATA / final command b.ne
    text = elf.sections[".text"]
    t_off, t_size = text["off"], text["size"]
    n_words = t_size // 4
    words = struct.unpack_from(f"<{n_words}I", d, t_off)

    # Check if parseCommonCmd symbol exists to narrow scan window
    sym_hits = elf.find_symbols("parseCommonCmd")
    if sym_hits:
        nm, va, sz = sym_hits[0]
        scan_start_off = elf.va_to_off(va)
        scan_end_off = scan_start_off + max(sz, 0x3000)
        print(f"  composer genmeta: located symbol {nm} at va={va:#x} size={sz:#x}")
    else:
        scan_start_off, scan_end_off = t_off, t_off + t_size
        print("  composer genmeta: no symbol table, scanning full .text for HWC2 command 0x040d/0x040e chain")

    # Search for: cmp wR, #0x40d, lsl #12 (0x7150341f | (R<<5)) or mov wR2, #0x040d0000 (0x52a081a0 | R2)
    # Also handle 0x040c0000 (SET_LAYER_PER_FRAME_METADATA_KEYS, 0x52a08180) and 0x040b0000 (0x52a08160)
    # In QtiComposerClient::CommandReader::parseCommonCmd(), the final case compares against 0x040d0000
    # (SET_LAYER_Z_ORDER is 0x040d0000, SET_LAYER_GENERIC_METADATA is 0x040e0000) or 0x040c0000/0x040b0000,
    # followed within a few instructions by `b.ne <ret_false>` where <ret_false> sits right after `mov wX, #1`.
    def is_mov_w_imm1(w: int) -> bool:
        return (w & 0xFFFFFFE0) == 0x52800020  # mov wReg, #1

    def is_safe_parsed_true(addr: int) -> bool:
        w0 = struct.unpack_from("<I", d, addr)[0]
        if not is_mov_w_imm1(w0):
            return False
        reg = w0 & 0x1F
        if reg >= 19:
            return True  # callee-saved bool parsed register (e.g., w20/w21)
        if reg == 0 and addr + 4 < t_off + t_size:
            nxt = struct.unpack_from("<I", d, addr + 4)[0]
            # Require immediate epilogue (ret, branch, ldp, or TLS/stack-canary ldr xN,[xM,#0x28])
            if nxt == 0xD65F03C0 or (nxt & 0xFC000000) == 0x14000000 or (nxt & 0xFFC00000) == 0xA9400000 or (nxt & 0xFFFFFC00) == 0xF9401400:
                return True
        return False

    def is_mov_w_040d(w: int) -> bool:
        return (w & 0xFFFFFFE0) in (0x52A081A0, 0x52A08180, 0x52A08160, 0x52A081C0)  # 0x040b..0x040e << 16

    def is_cmp_w_040d(w: int) -> bool:
        # cmp wN, #0x40d, lsl #12 -> 0x7140001f | ((imm12)<<10) | (rn<<5)
        # Note: 0x040d0000 is 0x40d << 16, NOT << 12! Only movz/movk encodes << 16.
        return False

    candidates = []
    # Pattern A: mov wA, #0x040d0000 / 0x040c0000 / 0x040b0000 / 0x040e0000 ... cmp wB, wA ... b.ne <target>
    # Pattern B (check-only detection): b.ne target is already mov wX, #1
    s_i = max(0, (scan_start_off - t_off) // 4)
    e_i = min(n_words, (scan_end_off - t_off) // 4)
    for i in range(s_i, e_i):
        w = words[i]
        if not is_mov_w_040d(w):
            continue
        imm_hi = ((w >> 5) & 0xFFFF) << 16
        if imm_hi not in (0x040B0000, 0x040C0000, 0x040D0000, 0x040E0000):
            continue
        reg = w & 0x1F
        # Within next 8 instructions, look for cmp wX, wReg followed by b.ne <tgt>
        for j in range(i + 1, min(i + 10, e_i)):
            wj = words[j]
            # cmp wX, wReg == subs wzr, wX, wReg == 0x6b00001f | (reg<<16) | (rn<<5)
            if (wj & 0xFFE0FC1F) == 0x6B00001F and ((wj >> 16) & 0x1F) == reg:
                for k in range(j + 1, min(j + 4, e_i)):
                    wk = words[k]
                    pc_k = t_off + k * 4
                    dec = bcond_decode(wk, pc_k)
                    if dec and dec[0] == 1:  # b.ne
                        tgt = dec[1]
                        if t_off <= tgt - 8 and tgt + 4 <= t_off + t_size:
                            prev1 = struct.unpack_from("<I", d, tgt - 4)[0]
                            prev2 = struct.unpack_from("<I", d, tgt - 8)[0]
                            cur_t = struct.unpack_from("<I", d, tgt)[0]
                            if is_safe_parsed_true(tgt):
                                candidates.append(("already", imm_hi, pc_k, tgt, tgt))
                            elif is_safe_parsed_true(tgt - 4):
                                candidates.append(("patch", imm_hi, pc_k, tgt, tgt - 4))
                            elif is_safe_parsed_true(tgt - 8) and (prev1 & 0xFC000000) == 0x14000000:
                                # mov wX, #1 ; b <epilogue> ; ret_false
                                candidates.append(("patch", imm_hi, pc_k, tgt, tgt - 8))
                            else:
                                # Search up to 0x20 bytes before tgt for safe parsed=true mov wX, #1
                                for back in range(8, 0x24, 4):
                                    if tgt - back < t_off:
                                        break
                                    if is_safe_parsed_true(tgt - back):
                                        candidates.append(("patch", imm_hi, pc_k, tgt, tgt - back))
                                        break

    # Deduplicate by pc_k and prefer the highest command ID (0x040d0000 > 0x040c0000 > 0x040b0000)
    uniq = {}
    for c in candidates:
        uniq[c[2]] = c
    if not uniq:
        raise ValueError(
            "Could not auto-locate parseCommonCmd SET_LAYER_GENERIC_METADATA b.ne site in composer-service! "
            f"(md5={md5}, candidates=0)"
        )
    ordered = sorted(uniq.values(), key=lambda x: (x[1], x[2]), reverse=True)
    # Require highest command ID to have exact 1 hit
    top_cmd = ordered[0][1]
    top_hits = [c for c in ordered if c[1] == top_cmd]
    if len(top_hits) != 1:
        # Print diagnostics for debugging
        for c in ordered:
            print(f"  candidate: mode={c[0]} cmd={c[1]:#x} pc={c[2]:#x} tgt={c[3]:#x} new_tgt={c[4]:#x}")
        raise ValueError(f"Expected 1 final parseCommonCmd site for cmd={top_cmd:#x}, found {len(top_hits)}")

    # Print all found HWC2 command sites for transparency
    for c in ordered:
        print(f"  scan hit: mode={c[0]} cmd={c[1]:#x} pc={c[2]:#x} tgt={c[3]:#x} new_tgt={c[4]:#x}")
    if top_cmd >= 0x040E0000:
        print(f"  composer genmeta: 0x040e0000 already handled in composer-service (no patch needed)")
        return True

    mode, imm_hi, pc_k, old_tgt, new_tgt = top_hits[0]
    if mode == "already":
        print(f"  composer genmeta: already patched at {pc_k:#x} (cmd={imm_hi:#x} -> {new_tgt:#x})")
        return True
    if check_only:
        return False
    # Verify target instruction is indeed mov wX, #1
    new_insn = struct.unpack_from("<I", d, new_tgt)[0]
    assert is_mov_w_imm1(new_insn), f"new_tgt {new_tgt:#x} is not mov wX,#1: {new_insn:#x}"
    # Verify we aren't leaving a fallthrough mismatch: check instruction at old_tgt
    old_tgt_insn = struct.unpack_from("<I", d, old_tgt)[0]
    print(
        f"  composer genmeta: cmd={imm_hi:#x} at pc={pc_k:#x} b.ne {old_tgt:#x} (insn={old_tgt_insn:#x}) "
        f"-> b.ne {new_tgt:#x} (mov w{new_insn & 0x1f}, #1)"
    )
    struct.pack_into("<I", d, pc_k, bcond_encode(1, pc_k, new_tgt))
    return True


def patch_composer_planealpha(d: bytearray, check_only: bool) -> bool:
    n = len(d) // 4
    w = struct.unpack_from(f"<{n}I", d)
    already = [i for i in range(n - 6) if list(w[i : i + 6]) == PLANEALPHA_NEW and w[i + 6] == MOV_W8_255F]
    if already:
        print(f"  composer planealpha: already patched at {already[0] * 4:#x}")
        return True

    sites = []
    for i in range(n - 7):
        if (w[i], w[i + 1], w[i + 3], w[i + 4], w[i + 6]) != (
            FCMP_S0_0,
            MOV_W8_4,
            FMOV_S1_1,
            FCMP_S0_S1,
            MOV_W8_255F,
        ):
            continue
        mi = bcond_decode(w[i + 2], (i + 2) * 4)
        gt = bcond_decode(w[i + 5], (i + 5) * 4)
        if not mi or not gt or mi[0] != 0x4 or gt[0] != 0xC or mi[1] != gt[1]:
            continue
        err_off = mi[1]
        if 0 <= err_off < len(d) - 4 and struct.unpack_from("<I", d, err_off)[0] == MOV_W0_W8:
            sites.append(i)

    if len(sites) != 1:
        raise ValueError(f"Expected 1 SetLayerPlaneAlpha site, found {len(sites)}")
    if check_only:
        return False
    off = sites[0] * 4
    struct.pack_into("<6I", d, off, *PLANEALPHA_NEW)
    print(f"  composer planealpha: patched at {off:#x} (clamped to [0.0, 1.0])")
    return True


def patch_audio_ultrasound(path: Path, check_only: bool) -> tuple[bool, bool]:
    d = bytearray(path.read_bytes())
    elf = SimpleELF(d)
    syms = [s for s in elf.find_symbols("ultrasound_extn_set_parameters") if s[0] == "ultrasound_extn_set_parameters"]
    if not syms:
        syms = elf.find_symbols("ultrasound_extn_set_parameters")
    if not syms:
        print(f"  audio {path.name}: no ultrasound_extn_set_parameters symbol (skipped)")
        return True, False

    # Deduplicate by st_value
    seen_vals = set()
    patched_any = False
    for nm, st_value, st_size in syms:
        if st_value in seen_vals:
            continue
        seen_vals.add(st_value)
        if elf.cls == 2:
            off = elf.va_to_off(st_value)
            stub = AARCH64_RET0
            desc = "AArch64 (mov w0,#0; ret)"
        else:
            is_thumb = (st_value & 1) == 1
            off = elf.va_to_off(st_value & ~1)
            stub = THUMB_RET0 if is_thumb else ARM_RET0
            desc = "Thumb (movs r0,#0; bx lr)" if is_thumb else "ARM (mov r0,#0; bx lr)"

        # ELF-01: refuse to overwrite past symbol bounds when st_size is known.
        if st_size != 0 and st_size < len(stub):
            raise ValueError(f"audio {path.name}: symbol {nm} st_size={st_size} smaller than stub ({len(stub)} B)")

        cur = bytes(d[off : off + len(stub)])
        if cur == stub:
            print(f"  audio {path.name}: {nm} at {off:#x} already patched ({desc})")
            continue
        if check_only:
            return False, True
        d[off : off + len(stub)] = stub
        print(f"  audio {path.name}: patched {nm} at {off:#x} ({cur.hex()} -> {stub.hex()}, {desc})")
        patched_any = True

    if patched_any:
        # In-place write to keep inode, owner, mode, SELinux xattrs intact!
        with open(path, "r+b") as f:
            f.write(d)
            f.truncate()
    return True, True


def main() -> None:
    args = sys.argv[1:]
    check_only = False
    if "--check" in args:
        check_only = True
        args.remove("--check")
    if len(args) != 1:
        raise SystemExit("Usage: patch_vili_vendor_hals.py [--check] <vendor_tree_root>")

    vendor_root = Path(args[0])
    composer = vendor_root / "bin/hw/vendor.qti.hardware.display.composer-service"
    if not composer.is_file():
        raise SystemExit(f"ERROR: composer-service not found at {composer}")

    print(f"Checking composer-service: {composer} (md5={hashlib.md5(composer.read_bytes()).hexdigest()})")
    comp_data = bytearray(composer.read_bytes())
    comp_elf = SimpleELF(comp_data)
    ok_gm = patch_composer_genmeta(comp_data, comp_elf, check_only)
    ok_pa = patch_composer_planealpha(comp_data, check_only)
    if not (ok_gm and ok_pa):
        raise SystemExit(1)
    if not check_only:
        with open(composer, "r+b") as f:
            f.write(comp_data)
            f.truncate()
        print(f"  composer-service saved in-place (md5={hashlib.md5(comp_data).hexdigest()})")

    audio_libs = sorted(
        list((vendor_root / "lib/hw").glob("audio.primary.*.so"))
        + list((vendor_root / "lib64/hw").glob("audio.primary.*.so"))
    )
    if not audio_libs:
        raise SystemExit("ERROR: No audio.primary.*.so found under vendor/lib{,64}/hw!")
    audio_matched = 0
    for lib in audio_libs:
        ok, matched = patch_audio_ultrasound(lib, check_only)
        if not ok:
            raise SystemExit(1)
        if matched:
            audio_matched += 1
    # ELF-02: require at least one audio.primary.*.so to contain ultrasound_extn_set_parameters.
    if audio_matched == 0:
        raise SystemExit("ERROR: ultrasound_extn_set_parameters symbol not found in any audio.primary.*.so!")

    print("patch_vili_vendor_hals: PASS")


if __name__ == "__main__":
    main()
