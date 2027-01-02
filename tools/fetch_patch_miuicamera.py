#!/usr/bin/env python3
"""Fetch, verify, patch, compile shim, zipalign, and sign HyperOS 3 Leica Camera v6.7 for vili.

Upstream pins:
- skyyverse/proprietary_vendor_xiaomi_miuicamera @ c405c6d93d526ce2a06a096fdfcc57171fd028fe
  (MiuiCamera 6.7.0002800 Standalone v2.0, zero LSPosed, Android 17 native, 26 custom LUTs)
- baksmali-2.5.2.jar & smali-2.5.2.jar (pinned SHA-256)
- LineageOS/android_build @ e5aaa62172df0f321e68133fa30f42316376bfe8 public AOSP testkey
  (deterministic signing key across dirty flashes without storing private keys in git)
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dexmethod as dm  # noqa: E402
from patch_oplus_services import verify_dex_method_boundaries  # noqa: E402

SKY_COMMIT = "c405c6d93d526ce2a06a096fdfcc57171fd028fe"
SKY_BASE = f"https://raw.githubusercontent.com/skyyverse/proprietary_vendor_xiaomi_miuicamera/{SKY_COMMIT}/proprietary"
AOSP_BUILD_COMMIT = "e5aaa62172df0f321e68133fa30f42316376bfe8"
AOSP_SEC_BASE = f"https://raw.githubusercontent.com/LineageOS/android_build/{AOSP_BUILD_COMMIT}/target/product/security"

APK_PARTS = [f"MiuiCamera.apk.part0{i}" for i in range(5)]
APK_SIZE = 217_571_213
APK_SHA256 = "0aee0178e6890ec59b5d904f4ea67dac018813a19ace744e31097945c9b611b7"

XIAOMI_LIBS: dict[str, tuple[int, str]] = {
    "libcamera_algoup_jni.xiaomi.so": (89_112, "697acda158e854c9ed20a6fbc4255d8e44d24b650549842240982295910a86bd"),
    "libcamera_mianode_jni.xiaomi.so": (97_400, "9a04bcdd4f49fcf551641479a326e494db3980589a08c9aa7a04600b86816907"),
    "libmicampostproc_client.so": (131_536, "e7dd171014e4a2006791020b2a8628977b2cef5d0bc7e82d7fbd11c4e991824d"),
    "vendor.xiaomi.hardware.campostproc@1.0.so": (207_104, "26b3077abc3448c481b0b863586797883f45d9da9d5a5281ebcf2f58d397f929"),
}

SHIM_NAME = "libgui_shim_miuicamera.so"
SHIM_SYMBOL = "_ZN7android18BnProducerListener16onBufferDetachedEi"

LUT_PNGS: tuple[str, ...] = (
    "102_SummerDay.png",
    "103_Fantasy.png",
    "104_Meet.png",
    "105_WindSing.png",
    "106_Lost.png",
    "107_Central.png",
    "108_NorthernEurope.png",
    "109_Rome.png",
    "110_BlackGold.png",
    "111_GreenOrange.png",
    "112_Cyberpunk.png",
    "113_BlackIce.png",
    "121_BBP.png",
    "122_Mystery.png",
    "123_Lime.png",
    "124_Summer.png",
    "125_Tango.png",
    "126_Fantasy.png",
    "127_Slumber.png",
    "128_Carmen.png",
)

TOOLS: dict[str, tuple[str, str]] = {
    "baksmali-2.5.2.jar": (
        "https://bitbucket.org/JesusFreke/smali/downloads/baksmali-2.5.2.jar",
        "d3116248cce4f82ec5a31eb7f95ee75daff42ddf6eed0ab573973dc53fbad2e5",
    ),
    "smali-2.5.2.jar": (
        "https://bitbucket.org/JesusFreke/smali/downloads/smali-2.5.2.jar",
        "9544299578b16f771d8aa8eaefe0d3718ca03478c16f3c356f2fcf1366bfb116",
    ),
    "testkey.x509.pem": (
        f"{AOSP_SEC_BASE}/testkey.x509.pem",
        "a4384ba815b9499a5ce349b4e33c1755278873fe2eac150a068823f526e6dbde",
    ),
    "testkey.pk8": (
        f"{AOSP_SEC_BASE}/testkey.pk8",
        "495675d32e89a149d5abe191f4e9c0e218b9068714e9b53a7c91e164a0741a23",
    ),
}

OLD_ULTRA_HD = "2:9248x6944"
NEW_ULTRA_HD = "3:12000x9000"
OLD_DEVICE_WM = "POCO F4"
NEW_DEVICE_WM = "Xiaomi 11T Pro"

SIG_ENTRY_RE = re.compile(r"^META-INF/(?:MANIFEST\.MF|[^/]+\.(?:SF|RSA|DSA|EC))$", re.I)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def download_verified(
    url: str,
    dst: Path,
    expected_sha256: str | None = None,
    expected_size: int | None = None,
    retries: int = 3,
) -> Path:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.is_file():
        ok_size = expected_size is None or dst.stat().st_size == expected_size
        ok_sha = expected_sha256 is None or sha256_file(dst) == expected_sha256
        if ok_size and ok_sha:
            return dst
        dst.unlink(missing_ok=True)

    tmp = dst.with_suffix(dst.suffix + ".tmp")
    last_err: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            tmp.unlink(missing_ok=True)
            req = urllib.request.Request(url, headers={"User-Agent": "vili-coloros17-port/1.0"})
            with urllib.request.urlopen(req, timeout=90) as resp, tmp.open("wb") as wf:
                while True:
                    chunk = resp.read(1024 * 1024)
                    if not chunk:
                        break
                    wf.write(chunk)
            if expected_size is not None and tmp.stat().st_size != expected_size:
                raise ValueError(f"size mismatch for {dst.name}: got {tmp.stat().st_size}, expected {expected_size}")
            if expected_sha256 is not None:
                got = sha256_file(tmp)
                if got != expected_sha256:
                    raise ValueError(f"SHA-256 mismatch for {dst.name}: got {got}, expected {expected_sha256}")
            os.replace(tmp, dst)
            return dst
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            last_err = exc
            tmp.unlink(missing_ok=True)
            if attempt < retries:
                time.sleep(2 ** attempt)
    raise RuntimeError(f"Failed downloading {url} after {retries} attempts: {last_err}")


def parse_elf64(path: Path) -> tuple[int, str | None, list[str], set[str]]:
    data = path.read_bytes()
    if len(data) < 64 or data[:4] != b"\x7fELF" or data[4] != 2 or data[5] != 1:
        raise ValueError(f"{path.name}: not a little-endian ELF64 binary")
    e_machine = struct.unpack_from("<H", data, 18)[0]
    e_shoff = struct.unpack_from("<Q", data, 40)[0]
    e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", data, 58)
    secs = [struct.unpack_from("<IIQQQQIIQQ", data, e_shoff + i * e_shentsize) for i in range(e_shnum)]
    shstr_off = secs[e_shstrndx][4]

    def sec_name(sh: tuple[int, ...]) -> str:
        p = shstr_off + sh[0]
        return data[p : data.find(b"\x00", p)].decode("utf-8", errors="replace")

    by_name = {sec_name(sh): sh for sh in secs}
    if ".dynamic" not in by_name or ".dynstr" not in by_name or ".dynsym" not in by_name:
        raise ValueError(f"{path.name}: missing dynamic ELF sections")
    dynstr_off = by_name[".dynstr"][4]

    def dstr(off: int) -> str:
        p = dynstr_off + off
        return data[p : data.find(b"\x00", p)].decode("utf-8", errors="replace")

    soname: str | None = None
    needed: list[str] = []
    dyn = by_name[".dynamic"]
    for off in range(dyn[4], dyn[4] + dyn[5], 16):
        tag, val = struct.unpack_from("<qQ", data, off)
        if tag == 0:
            break
        if tag == 1:
            needed.append(dstr(val))
        elif tag == 14:
            soname = dstr(val)

    exports: set[str] = set()
    dsym = by_name[".dynsym"]
    for off in range(dsym[4], dsym[4] + dsym[5], 24):
        st_name, _st_info, _st_other, st_shndx, _st_val, _st_size = struct.unpack_from("<IBBHQQ", data, off)
        if st_shndx != 0:
            sym = dstr(st_name)
            if sym:
                exports.add(sym)
    return e_machine, soname, needed, exports


def verify_elf64_shim(path: Path) -> None:
    e_machine, soname, needed, exports = parse_elf64(path)
    if e_machine != 183:
        raise ValueError(f"{path.name}: expected AArch64 (183), got e_machine={e_machine}")
    if soname != SHIM_NAME:
        raise ValueError(f"{path.name}: expected SONAME={SHIM_NAME}, got {soname!r}")
    if needed:
        raise ValueError(f"{path.name}: expected empty DT_NEEDED, got {needed}")
    if SHIM_SYMBOL not in exports:
        raise ValueError(f"{path.name}: missing exported symbol {SHIM_SYMBOL}")


def verify_xiaomi_so(path: Path, expected_soname: str) -> None:
    e_machine, soname, needed, _exports = parse_elf64(path)
    if e_machine != 183:
        raise ValueError(f"{path.name}: expected AArch64 (183), got e_machine={e_machine}")
    if soname != expected_soname:
        raise ValueError(f"{path.name}: expected SONAME={expected_soname}, got {soname!r}")
    if expected_soname == "libmicampostproc_client.so" and "libhidltransport.so" in needed:
        raise ValueError(f"{path.name}: unexpected legacy DT_NEEDED libhidltransport.so")


def verify_dex_checksums(dex: bytes, label: str = "dex") -> None:
    if len(dex) < 112 or dex[:4] != b"dex\n":
        raise ValueError(f"{label}: invalid DEX header")
    want_sha1 = hashlib.sha1(dex[32:]).digest()
    if dex[12:32] != want_sha1:
        raise ValueError(f"{label}: DEX SHA-1 signature mismatch")
    import zlib
    want_adler = struct.pack("<I", zlib.adler32(dex[12:]) & 0xFFFFFFFF)
    if dex[8:12] != want_adler:
        raise ValueError(f"{label}: DEX Adler-32 checksum mismatch")


def verify_munch_algoup_dex(dex: bytes) -> None:
    parsed = dm.Dex(dex)
    expectations = {
        "R7": ((0x1012, 0x000F), "isSupportAlgoUp=true"),
        "o5": ((0x0012, 0x000F), "MIVI2=false"),
        "s5": ((0x1012, 0x000F), "Macro=true"),
        "G6": ((0x0012, 0x000F), "isSupportUltraWideBokeh=false"),
    }
    for meth_name, (want_words, desc) in expectations.items():
        matches = list(parsed.find("Lcom/mi/device/Munch;", meth_name, "()Z"))
        if len(matches) != 1:
            raise ValueError(f"classes12.dex: expected 1 Munch->{meth_name}()Z method, found {len(matches)}")
        off, size, _proto = matches[0]
        if size != 4:
            raise ValueError(f"classes12.dex: Munch->{meth_name}()Z ({desc}) unexpected code size={size}")
        got_words = struct.unpack_from("<2H", dex, off)
        if got_words != want_words:
            raise ValueError(
                f"classes12.dex: Munch->{meth_name}()Z ({desc}) expected {want_words!r}, got {got_words!r}"
            )


def _find_picture_size_loop_patch_offset(dex: bytes, off: int, size: int) -> tuple[int, str]:
    """Locate the premature loop-break `goto +2` after rejecting an oversized candidate in LF1/w3;->a.

    When LF1/w3;->a(List, float ratio, int limit, int mode) scans sizes descending (12000x9000 first)
    with Common.n0()F == 0.0f (v12 == 0) and area > limit (e.g., 108MP > 6000*4500 binning limit),
    it sets v6 = null and executes `goto +2` to `if-nez v12, -28`, breaking out with Size(0, 0)
    instead of continuing the loop to find 4000x3000. Lo6/n;->o() then fabricates unsupported 6000x4500.
    Patching `goto +2` (0x0228) -> `goto -26` (0xe628) jumps to the loop-continue block (const/4 v3, 2;
    const/4 v4, 1; goto loop_head), matching the high-accuracy branch's `if-eqz v7, loop_head` behavior.
    """
    words = struct.unpack_from(f"<{size // 2}H", dex, off)
    # Anchor (10 code units = 20 bytes) at normal-accuracy limit check:
    #   +0: cmp-long v3, v10, v3   (0331 030a)
    #   +2: if-gtz v3, +3          (033c 0003)
    #   +4: goto +3                (0328)
    #   +5: move-object v6, v5     (5607)
    #   +6: goto +2 (0228) OR goto -26 (e628)
    #   +7: move-object v6, v8     (8607)
    #   +8: if-nez v12, -28        (0c39 ffe4)
    hits: list[tuple[int, str]] = []
    for k in range(26, len(words) - 9):
        if (
            words[k] == 0x0331
            and words[k + 1] == 0x030A
            and words[k + 2] == 0x033C
            and words[k + 3] == 0x0003
            and words[k + 4] == 0x0328
            and words[k + 5] == 0x5607
            and words[k + 7] == 0x8607
            and words[k + 8] == 0x0C39
            and words[k + 9] == 0xFFE4
        ):
            # Target of `if-nez v12, -28` (and patched `goto -26`) is k + 8 - 28 = k - 20.
            cont_pc = k - 20
            if cont_pc < 0 or words[cont_pc : cont_pc + 3] != (0x2312, 0x1412, 0x9E28):
                continue
            if words[k + 6] == 0x0228:
                hits.append((off + (k + 6) * 2, "unpatched"))
            elif words[k + 6] == 0xE628:
                hits.append((off + (k + 6) * 2, "patched"))
    if len(hits) != 1:
        raise ValueError(
            f"classes.dex LF1/w3;->a: expected 1 binning-size loop guard pattern, found {len(hits)}: {hits}"
        )
    return hits[0]


def patch_classes0_dex(dex: bytes, check_only: bool = False) -> tuple[bytes, str]:
    parsed = dm.Dex(dex)
    matches = list(parsed.find("LF1/w3;", "a", "(Ljava/util/List;FII)Landroid/util/Size;"))
    if len(matches) != 1:
        raise ValueError(
            f"classes.dex: expected 1 LF1/w3;->a(List,F,I,I)Size method, found {len(matches)}"
        )
    off, size, _proto = matches[0]
    patch_pos, state = _find_picture_size_loop_patch_offset(dex, off, size)
    if state == "patched":
        verify_dex_method_boundaries(dex, off, size)
        verify_dex_checksums(dex, "classes.dex")
        return dex, f"already patched at {patch_pos:#x}"
    if check_only:
        raise ValueError(f"classes.dex LF1/w3;->a NOT patched (break jump at {patch_pos:#x})")
    buf = bytearray(dex)
    struct.pack_into("<H", buf, patch_pos, 0xE628)  # goto -26 -> loop continue
    verify_dex_method_boundaries(bytes(buf), off, size)
    dm.fix_header(buf)
    result = bytes(buf)
    verify_dex_checksums(result, "classes.dex")
    return result, f"patched at {patch_pos:#x}"


def _find_ldw_a_m_patch_offset(dex: bytes, off: int, size: int) -> tuple[int, str]:
    """Locate the `if-eqz v1, +14` guarding `new-instance v1, Lcom/mi/device/Munch;` in LDw/a;->m."""
    parsed = dm.Dex(dex)
    # Build lookup sets dynamically so the check doesn't depend on hardcoded DEX indices.
    munch_str_ids = {i for i in range(parsed.str_n) if parsed.s(i) == "munch"}
    munch_type_ids = {i for i in range(parsed.type_n) if parsed.t(i) == "Lcom/mi/device/Munch;"}
    starts_with_mids = {
        i for i in range(parsed.meth_n)
        if parsed.method(i) == ("Ljava/lang/String;", "startsWith", "(Ljava/lang/String;)Z")
    }
    if not munch_str_ids or not munch_type_ids or not starts_with_mids:
        raise ValueError("classes2.dex: missing expected Munch / String.startsWith symbols")

    words = struct.unpack_from(f"<{size // 2}H", dex, off)
    # Pattern (10 code units = 20 bytes):
    #   +0: const-string v1, "munch"           (011a <str_idx>)
    #   +2: invoke-virtual {v0, v1}, startsWith (206e <meth_idx> 0010)
    #   +5: move-result v1                     (010a)
    #   +6: if-eqz v1, +14  (0138 000e) OR nop; nop (0000 0000)
    #   +8: new-instance v1, Lcom/mi/device/Munch; (0122 <type_idx>)
    hits: list[tuple[int, str]] = []
    for k in range(len(words) - 9):
        if (
            words[k] == 0x011A
            and words[k + 1] in munch_str_ids
            and words[k + 2] == 0x206E
            and words[k + 3] in starts_with_mids
            and words[k + 4] == 0x0010
            and words[k + 5] == 0x010A
            and words[k + 8] == 0x0122
            and words[k + 9] in munch_type_ids
        ):
            if words[k + 6] == 0x0138 and words[k + 7] == 0x000E:
                hits.append((off + (k + 6) * 2, "unpatched"))
            elif words[k + 6] == 0x0000 and words[k + 7] == 0x0000:
                hits.append((off + (k + 6) * 2, "patched"))
    if len(hits) != 1:
        raise ValueError(f"classes2.dex LDw/a;->m: expected 1 Munch guard pattern, found {len(hits)}: {hits}")
    return hits[0]


def patch_classes2_dex(dex: bytes, check_only: bool = False) -> tuple[bytes, str]:
    parsed = dm.Dex(dex)
    matches = list(parsed.find("LDw/a;", "m", None))
    if len(matches) != 1:
        raise ValueError(f"classes2.dex: expected 1 LDw/a;->m method, found {len(matches)}")
    off, size, _proto = matches[0]
    patch_pos, state = _find_ldw_a_m_patch_offset(dex, off, size)
    if state == "patched":
        verify_dex_method_boundaries(dex, off, size)
        verify_dex_checksums(dex, "classes2.dex")
        return dex, f"already patched at {patch_pos:#x}"
    if check_only:
        raise ValueError(f"classes2.dex LDw/a;->m NOT patched (guard at {patch_pos:#x})")
    buf = bytearray(dex)
    buf[patch_pos : patch_pos + 4] = b"\x00\x00\x00\x00"  # nop; nop
    verify_dex_method_boundaries(bytes(buf), off, size)
    dm.fix_header(buf)
    result = bytes(buf)
    verify_dex_checksums(result, "classes2.dex")
    return result, f"patched at {patch_pos:#x}"


def patch_classes12_dex(dex: bytes, work_dir: Path) -> bytes:
    baksmali = download_verified(TOOLS["baksmali-2.5.2.jar"][0], work_dir / "tools" / "baksmali-2.5.2.jar", TOOLS["baksmali-2.5.2.jar"][1])
    smali = download_verified(TOOLS["smali-2.5.2.jar"][0], work_dir / "tools" / "smali-2.5.2.jar", TOOLS["smali-2.5.2.jar"][1])

    stage = work_dir / "classes12_stage"
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True)
    in_dex = stage / "classes12.dex"
    smali_dir = stage / "smali"
    out_dex = stage / "classes12_patched.dex"
    in_dex.write_bytes(dex)

    subprocess.run(["java", "-jar", str(baksmali), "d", "-a", "28", "-o", str(smali_dir), str(in_dex)], check=True)

    munch_smali = smali_dir / "com" / "mi" / "device" / "Munch.smali"
    if not munch_smali.is_file():
        raise ValueError(f"Missing {munch_smali} after baksmali")
    munch_txt = munch_smali.read_text(encoding="utf-8")
    cnt_uhd = munch_txt.count(f'"{OLD_ULTRA_HD}"')
    if cnt_uhd != 1:
        raise ValueError(f"Munch.smali: expected 1 occurrence of \"{OLD_ULTRA_HD}\", found {cnt_uhd}")
    munch_txt = munch_txt.replace(f'"{OLD_ULTRA_HD}"', f'"{NEW_ULTRA_HD}"', 1)

    # Virtual method R7()Z has registers=1, ins=1, so baksmali prints p0 (or v0 with --use-locals).
    r7_re = re.compile(r"(\.method\s+public\s+R7\(\)Z\b.*?const/4\s+(?:v0|p0),\s+0x)0(\b.*?\.end\s+method)", re.S)
    munch_txt, r7_count = r7_re.subn(r"\g<1>1\g<2>", munch_txt)
    if r7_count != 1:
        raise ValueError(f"Munch.smali: expected 1 R7()Z const/4 p0/v0, 0x0 block, found {r7_count}")

    # Disable CommonKseries->G6()Z (isSupportUltraWideBokeh) on vili: Camera 5 is fixed-1x Wide+UW depth
    # bokeh with no telephoto/UW bokeh switch, so G6()Z=true renders a broken dark square item 34 box in
    # Portrait UI and triggers invalid Portrait focal-length zoom queries.
    if re.search(r"\.method\s+public\s+(?:final\s+)?G6\(\)Z\b", munch_txt):
        raise ValueError("Munch.smali: unexpected pre-existing G6()Z override")
    munch_txt = (
        munch_txt.rstrip()
        + "\n\n.method public G6()Z\n"
        + "    .registers 1\n\n"
        + "    const/4 p0, 0x0\n\n"
        + "    return p0\n"
        + ".end method\n"
    )
    munch_smali.write_text(munch_txt, encoding="utf-8")

    patch_dir = smali_dir / "com" / "leicamod" / "patch"
    if not patch_dir.is_dir():
        raise ValueError(f"Missing {patch_dir} after baksmali")
    wm_replaced = 0
    for sf in sorted(patch_dir.glob("*.smali")):
        txt = sf.read_text(encoding="utf-8")
        c = txt.count(f'"{OLD_DEVICE_WM}"')
        if c:
            sf.write_text(txt.replace(f'"{OLD_DEVICE_WM}"', f'"{NEW_DEVICE_WM}"'), encoding="utf-8")
            wm_replaced += c
    if wm_replaced < 1:
        raise ValueError(f"com/leicamod/patch/*.smali: expected >=1 occurrence of \"{OLD_DEVICE_WM}\", found 0")

    subprocess.run(["java", "-jar", str(smali), "a", "-a", "28", "-o", str(out_dex), str(smali_dir)], check=True)
    patched = out_dex.read_bytes()
    if not patched.startswith(b"dex\n039\x00"):
        raise ValueError(f"classes12_patched.dex: unexpected magic {patched[:8]!r}")
    for req in (NEW_ULTRA_HD.encode(), NEW_DEVICE_WM.encode()):
        if req not in patched:
            raise ValueError(f"classes12_patched.dex: missing expected literal {req!r}")
    for bad in (OLD_ULTRA_HD.encode(), OLD_DEVICE_WM.encode()):
        if bad in patched:
            raise ValueError(f"classes12_patched.dex: still contains forbidden literal {bad!r}")
    verify_dex_checksums(patched, "classes12.dex")
    verify_munch_algoup_dex(patched)
    print(f"  [PASS] classes12.dex patched (AlgoUp(R7)=1, UltraWideBokeh(G6)=0, UltraHD {OLD_ULTRA_HD}->{NEW_ULTRA_HD}, watermark '{OLD_DEVICE_WM}'->'{NEW_DEVICE_WM}' x{wm_replaced})")
    return patched


def verify_patched_apk(apk_path: Path, verify_sig: bool = True) -> None:
    if not apk_path.is_file():
        raise ValueError(f"APK not found: {apk_path}")
    with zipfile.ZipFile(apk_path, "r") as z:
        names = set(z.namelist())
        for req in ("AndroidManifest.xml", "resources.arsc", "classes.dex", "classes2.dex", "classes12.dex"):
            if req not in names:
                raise ValueError(f"{apk_path.name}: missing {req}")
        for info in z.infolist():
            if info.filename == "resources.arsc" or (info.filename.startswith("lib/arm64-v8a/") and info.filename.endswith(".so")):
                if info.compress_type != zipfile.ZIP_STORED:
                    raise ValueError(f"{apk_path.name}: {info.filename} must be ZIP_STORED (got {info.compress_type})")
        c0 = z.read("classes.dex")
        _d0, msg0 = patch_classes0_dex(c0, check_only=True)
        print(f"  [PASS] {apk_path.name} classes.dex: {msg0}")
        c2 = z.read("classes2.dex")
        _d, msg = patch_classes2_dex(c2, check_only=True)
        print(f"  [PASS] {apk_path.name} classes2.dex: {msg}")
        c12 = z.read("classes12.dex")
        verify_dex_checksums(c12, "classes12.dex")
        verify_munch_algoup_dex(c12)
        for req in (NEW_ULTRA_HD.encode(), NEW_DEVICE_WM.encode()):
            if req not in c12:
                raise ValueError(f"{apk_path.name} classes12.dex: missing {req!r}")
        for bad in (OLD_ULTRA_HD.encode(), OLD_DEVICE_WM.encode()):
            if bad in c12:
                raise ValueError(f"{apk_path.name} classes12.dex: still contains {bad!r}")
        print(f"  [PASS] {apk_path.name} classes12.dex: AlgoUp(R7)=1, UltraWideBokeh(G6)=0, UltraHD={NEW_ULTRA_HD}, WM={NEW_DEVICE_WM}")

    if verify_sig and shutil.which("apksigner"):
        subprocess.run(["apksigner", "verify", "--verbose", str(apk_path)], check=True, stdout=subprocess.DEVNULL)
        print(f"  [PASS] apksigner verify {apk_path.name}")
    if shutil.which("zipalign"):
        subprocess.run(["zipalign", "-c", "-p", "4", str(apk_path)], check=True, stdout=subprocess.DEVNULL)
        print(f"  [PASS] zipalign -c -p 4 {apk_path.name}")


def repack_and_sign_apk(
    src_apk: Path,
    c0_new: bytes,
    c2_new: bytes,
    c12_new: bytes,
    work_dir: Path,
    out_apk: Path,
) -> None:
    unaligned = work_dir / "MiuiCamera_unaligned.apk"
    aligned = work_dir / "MiuiCamera_aligned.apk"
    unaligned.unlink(missing_ok=True)
    aligned.unlink(missing_ok=True)

    repl = {"classes.dex": c0_new, "classes2.dex": c2_new, "classes12.dex": c12_new}
    with zipfile.ZipFile(src_apk, "r") as zin, zipfile.ZipFile(unaligned, "w") as zout:
        for info in zin.infolist():
            if SIG_ENTRY_RE.match(info.filename):
                continue
            data = repl.get(info.filename)
            if data is None:
                data = zin.read(info.filename)
            zi = zipfile.ZipInfo(info.filename, info.date_time)
            zi.compress_type = info.compress_type
            zi.external_attr = info.external_attr
            zi.create_system = info.create_system
            zout.writestr(zi, data)

    subprocess.run(["zipalign", "-f", "-p", "4", str(unaligned), str(aligned)], check=True)
    subprocess.run(["zipalign", "-c", "-p", "4", str(aligned)], check=True)

    cert = download_verified(TOOLS["testkey.x509.pem"][0], work_dir / "tools" / "testkey.x509.pem", TOOLS["testkey.x509.pem"][1])
    pk8 = download_verified(TOOLS["testkey.pk8"][0], work_dir / "tools" / "testkey.pk8", TOOLS["testkey.pk8"][1])

    out_apk.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["apksigner", "sign", "--key", str(pk8), "--cert", str(cert), "--out", str(out_apk), str(aligned)], check=True)
    Path(str(out_apk) + ".idsig").unlink(missing_ok=True)
    subprocess.run(["apksigner", "verify", "--verbose", str(out_apk)], check=True, stdout=subprocess.DEVNULL)
    unaligned.unlink(missing_ok=True)
    aligned.unlink(missing_ok=True)
    print(f"  [PASS] Signed MiuiCamera.apk: {out_apk} ({out_apk.stat().st_size:,} B)")


def fetch_raw_apk(work_dir: Path) -> Path:
    raw_apk = work_dir / "raw" / "MiuiCamera_raw.apk"
    if raw_apk.is_file() and raw_apk.stat().st_size == APK_SIZE and sha256_file(raw_apk) == APK_SHA256:
        return raw_apk
    parts_dir = work_dir / "raw" / "parts"
    part_paths = []
    for pn in APK_PARTS:
        url = f"{SKY_BASE}/system/priv-app/MiuiCamera/{pn}"
        part_paths.append(download_verified(url, parts_dir / pn))
    tmp = raw_apk.with_suffix(".tmp")
    raw_apk.parent.mkdir(parents=True, exist_ok=True)
    with tmp.open("wb") as wf:
        for pp in part_paths:
            with pp.open("rb") as rf:
                shutil.copyfileobj(rf, wf, length=1024 * 1024)
    if tmp.stat().st_size != APK_SIZE:
        tmp.unlink(missing_ok=True)
        raise ValueError(f"Assembled APK size mismatch: got {tmp.stat().st_size}, expected {APK_SIZE}")
    got_sha = sha256_file(tmp)
    if got_sha != APK_SHA256:
        tmp.unlink(missing_ok=True)
        raise ValueError(f"Assembled APK SHA-256 mismatch: got {got_sha}, expected {APK_SHA256}")
    os.replace(tmp, raw_apk)
    print(f"  [PASS] Assembled & verified raw MiuiCamera.apk ({APK_SIZE:,} B)")
    return raw_apk


def compile_shim(shim_src: Path, out_so: Path) -> None:
    if not shim_src.is_file():
        raise ValueError(f"Missing shim source: {shim_src}")
    cc = shutil.which("aarch64-linux-gnu-gcc")
    if not cc:
        raise RuntimeError("aarch64-linux-gnu-gcc not found in PATH")
    out_so.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [cc, "-shared", "-fPIC", "-O2", "-nostdlib", f"-Wl,-soname,{SHIM_NAME}", "-o", str(out_so), str(shim_src)],
        check=True,
    )
    verify_elf64_shim(out_so)
    print(f"  [PASS] Compiled & verified {SHIM_NAME} ({out_so.stat().st_size:,} B)")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--work-dir", type=Path, help="Cache & staging directory")
    ap.add_argument("--out-dir", type=Path, help="Output directory with system/ and vendor/ subtrees")
    ap.add_argument("--shim-src", type=Path, default=Path(__file__).resolve().parent.parent / "camera" / "shims" / "libgui_shim_miuicamera.c")
    ap.add_argument("--check-apk", type=Path, help="Verify an already-patched MiuiCamera.apk and exit")
    ap.add_argument("--skip-java", action="store_true", help="Skip baksmali/smali classes12.dex & APK signing")
    ap.add_argument("--skip-compile", action="store_true", help="Skip compiling libgui_shim_miuicamera.so")
    args = ap.parse_args()

    if args.check_apk:
        verify_patched_apk(args.check_apk)
        return

    if not args.work_dir or not args.out_dir:
        raise SystemExit("ERROR: --work-dir and --out-dir are required (unless using --check-apk)")

    work_dir: Path = args.work_dir
    out_dir: Path = args.out_dir
    sys_lib64 = out_dir / "system" / "lib64"
    vendor_etc = out_dir / "vendor" / "etc"
    out_apk = out_dir / "system" / "priv-app" / "MiuiCamera" / "MiuiCamera.apk"
    sys_lib64.mkdir(parents=True, exist_ok=True)
    vendor_etc.mkdir(parents=True, exist_ok=True)

    print("=== [MiuiCamera] Fetching & verifying upstream v6.7 blobs ===")
    raw_apk = fetch_raw_apk(work_dir)
    for name, (sz, sha) in XIAOMI_LIBS.items():
        src = download_verified(f"{SKY_BASE}/system/lib64/{name}", work_dir / "raw" / "lib64" / name, sha, sz)
        verify_xiaomi_so(src, name)
        shutil.copy2(src, sys_lib64 / name)
        print(f"  [PASS] {name} ({sz:,} B)")

    for png in LUT_PNGS:
        src = download_verified(f"{SKY_BASE}/vendor/etc/{png}", work_dir / "raw" / "vendor_etc" / png)
        shutil.copy2(src, vendor_etc / png)
    print(f"  [PASS] Downloaded {len(LUT_PNGS)} Leica LUT PNGs -> {vendor_etc}")

    if not args.skip_compile:
        compile_shim(args.shim_src, sys_lib64 / SHIM_NAME)
    else:
        print("  [SKIP] libgui_shim_miuicamera.so compile (--skip-compile)")

    with zipfile.ZipFile(raw_apk, "r") as z:
        c0_raw = z.read("classes.dex")
        c2_raw = z.read("classes2.dex")
        c12_raw = z.read("classes12.dex")
    c0_patched, c0_msg = patch_classes0_dex(c0_raw, check_only=False)
    print(f"  [PASS] classes.dex {c0_msg}")
    c2_patched, c2_msg = patch_classes2_dex(c2_raw, check_only=False)
    print(f"  [PASS] classes2.dex {c2_msg}")

    if not args.skip_java:
        c12_patched = patch_classes12_dex(c12_raw, work_dir)
        repack_and_sign_apk(raw_apk, c0_patched, c2_patched, c12_patched, work_dir, out_apk)
        verify_patched_apk(out_apk)
    else:
        print("  [SKIP] classes12.dex smali patch & APK signing (--skip-java)")


if __name__ == "__main__":
    main()
