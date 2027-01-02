#!/usr/bin/env python3
"""Offline unit tests for fetch_patch_miuicamera.py and patch_vili_system.py camera props."""
from __future__ import annotations

import shutil
import struct
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_patch_miuicamera as fpm  # noqa: E402
import patch_vili_system as pvs  # noqa: E402

CACHED_AUDIT_DIR = Path(
    r"C:\Users\Andy\.gemini\antigravity\brain\6e12d7ff-e8e8-4016-bd7c-cac779735c53\scratch\fix9_camera_audit"
)


class TestFetchPatchMiuiCamera(unittest.TestCase):
    def test_classes2_patch_real_apk_and_idempotency(self) -> None:
        apk = CACHED_AUDIT_DIR / "MiuiCamera_sky_v67.apk"
        if not apk.is_file():
            self.skipTest(f"Cached APK not present: {apk}")
        with zipfile.ZipFile(apk, "r") as z:
            c2_raw = z.read("classes2.dex")
        patched, msg = fpm.patch_classes2_dex(c2_raw, check_only=False)
        self.assertIn("patched at", msg)
        self.assertNotEqual(patched, c2_raw)
        # Check-only passes on patched DEX and rejects unpatched DEX.
        patched2, msg2 = fpm.patch_classes2_dex(patched, check_only=True)
        self.assertIn("already patched", msg2)
        self.assertEqual(patched2, patched)
        with self.assertRaises(ValueError):
            fpm.patch_classes2_dex(c2_raw, check_only=True)

    def test_elf_validators_on_cached_libs(self) -> None:
        if not CACHED_AUDIT_DIR.is_dir():
            self.skipTest("Cached audit dir not present")
        for lib_name in fpm.XIAOMI_LIBS:
            p = CACHED_AUDIT_DIR / f"sky_{lib_name}"
            if p.is_file():
                fpm.verify_xiaomi_so(p, lib_name)
        shim = CACHED_AUDIT_DIR / "zeus_libgui_shim_miuicamera.so"
        if shim.is_file():
            fpm.verify_elf64_shim(shim)

    def test_elf_validator_rejects_bad_inputs(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            bad = Path(td) / "bad.so"
            bad.write_bytes(b"not-an-elf")
            with self.assertRaises(ValueError):
                fpm.verify_elf64_shim(bad)
            shim = CACHED_AUDIT_DIR / "zeus_libgui_shim_miuicamera.so"
            if shim.is_file():
                wrong_arch = Path(td) / "wrong_arch.so"
                data = bytearray(shim.read_bytes())
                struct.pack_into("<H", data, 18, 62)  # EM_X86_64
                wrong_arch.write_bytes(data)
                with self.assertRaises(ValueError):
                    fpm.verify_elf64_shim(wrong_arch)
                with self.assertRaises(ValueError):
                    fpm.verify_xiaomi_so(shim, "libmicampostproc_client.so")

    def test_patch_vili_system_camera_props_idempotent(self) -> None:
        base_prop = "\n".join(
            [
                "ro.build.display.id=TEST",
                "vendor.camera.aux.packagelist=android,com.oneplus.camera,com.oppo.camera",
                "persist.vendor.camera.privapp.list=com.oneplus.camera,com.oppo.camera",
                "persist.camera.privapp.list=com.oneplus.camera,com.oppo.camera",
                "debug.stagefright.ccodec=1",
                "",
            ]
        )
        cne_xml = "<permissions>\n</permissions>\n"
        with tempfile.TemporaryDirectory() as td:
            sys_dir = Path(td)
            (sys_dir / "etc" / "permissions").mkdir(parents=True)
            (sys_dir / "build.prop").write_text(base_prop, encoding="utf-8", newline="\n")
            (sys_dir / "etc" / "permissions" / "privapp-permissions-qti.xml").write_text(
                cne_xml, encoding="utf-8", newline="\n"
            )
            # --check fails before patch
            with self.assertRaises(ValueError):
                pvs.patch(sys_dir, check=True)
            # Apply once
            pvs.patch(sys_dir, check=False)
            out1 = (sys_dir / "build.prop").read_text(encoding="utf-8")
            self.assertIn("debug.stagefright.ccodec=4", out1)
            for key in (
                "vendor.camera.aux.packagelist=",
                "persist.vendor.camera.privapp.list=",
                "persist.camera.privapp.list=",
            ):
                hits = [l for l in out1.splitlines() if l.startswith(key)]
                self.assertEqual(len(hits), 1)
                self.assertIn("com.android.camera", hits[0])
                self.assertIn("com.oneplus.camera", hits[0])
            for req in (
                "ro.com.google.lens.oem_camera_package=com.android.camera",
                "ro.miui.notch=1",
                "ro.product.mod_device=vili_global",
                "ro.miui.ui.version.code=816",
                "ro.miui.ui.version.name=V816",
            ):
                self.assertEqual(out1.splitlines().count(req), 1)
            # --check passes and second apply is a no-op
            pvs.patch(sys_dir, check=True)
            pvs.patch(sys_dir, check=False)
            out2 = (sys_dir / "build.prop").read_text(encoding="utf-8")
            self.assertEqual(out1, out2)

    def test_verify_apk_rejects_missing_file(self) -> None:
        with self.assertRaises(ValueError):
            fpm.verify_patched_apk(Path("/nonexistent/MiuiCamera.apk"), verify_sig=False)

    def test_lut_list_unique_and_nonempty(self) -> None:
        self.assertEqual(len(fpm.LUT_PNGS), 20)
        self.assertEqual(len(set(fpm.LUT_PNGS)), 20)
        self.assertTrue(all(n.endswith(".png") for n in fpm.LUT_PNGS))


if __name__ == "__main__":
    unittest.main(verbosity=2)
