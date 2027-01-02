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
import build_camera_ksu_module as bcm  # noqa: E402
import dexmethod as dm  # noqa: E402
import fetch_patch_miuicamera as fpm  # noqa: E402
import patch_vili_system as pvs  # noqa: E402

CACHED_AUDIT_DIR = Path(
    r"C:\Users\Andy\.gemini\antigravity\brain\6e12d7ff-e8e8-4016-bd7c-cac779735c53\scratch\fix9_camera_audit"
)


class TestFetchPatchMiuiCamera(unittest.TestCase):
    def test_classes0_patch_real_apk_and_idempotency(self) -> None:
        apk = CACHED_AUDIT_DIR / "MiuiCamera_sky_v67.apk"
        if not apk.is_file():
            self.skipTest(f"Cached APK not present: {apk}")
        with zipfile.ZipFile(apk, "r") as z:
            c0_raw = z.read("classes.dex")
        patched, msg = fpm.patch_classes0_dex(c0_raw, check_only=False)
        self.assertIn("patched at", msg)
        self.assertNotEqual(patched, c0_raw)
        # Check-only passes on patched DEX and rejects unpatched DEX.
        patched2, msg2 = fpm.patch_classes0_dex(patched, check_only=True)
        self.assertIn("already patched", msg2)
        self.assertEqual(patched2, patched)
        with self.assertRaises(ValueError):
            fpm.patch_classes0_dex(c0_raw, check_only=True)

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
                val = hits[0].split("=", 1)[1]
                self.assertLessEqual(len(val), pvs.PROP_VALUE_MAX)
                self.assertIn("com.oneplus.camera", val)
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

    def test_patch_vili_system_prunes_legacy_and_rejects_unprunable(self) -> None:
        donor_95 = (
            "persist.vendor.camera.privapp.list="
            "com.oneplus.camera,com.oppo.camera,com.oplus.engineercamera,com.oplus.camera\n"
        )
        patched = pvs.camera_prop(donor_95)
        line = next(l for l in patched.splitlines() if l.startswith("persist.vendor.camera.privapp.list="))
        val = line.split("=", 1)[1]
        self.assertLessEqual(len(val), pvs.PROP_VALUE_MAX)
        self.assertIn("com.oplus.camera", val)
        self.assertIn("com.oplus.engineercamera", val)
        self.assertIn("com.android.camera", val)
        self.assertEqual(pvs.camera_prop(patched), patched)

        unprunable = (
            "persist.vendor.camera.privapp.list="
            + "com.example.very.long.camera.package.name.alpha,"
            + "com.example.very.long.camera.package.name.beta\n"
        )
        with self.assertRaises(ValueError):
            pvs.camera_prop(unprunable)

    def test_verify_munch_algoup_dex_rejects_unpatched_and_missing_g6(self) -> None:
        apk = CACHED_AUDIT_DIR / "MiuiCamera_sky_v67.apk"
        if not apk.is_file():
            self.skipTest(f"Cached APK not present: {apk}")
        with zipfile.ZipFile(apk, "r") as z:
            c12_raw = z.read("classes12.dex")
        with self.assertRaises(ValueError):
            fpm.verify_munch_algoup_dex(c12_raw)
        # Even after patching R7()Z=1, raw classes12.dex lacks Munch->G6()Z=0 so validator must reject it.
        parsed = dm.Dex(c12_raw)
        matches = list(parsed.find("Lcom/mi/device/Munch;", "R7", "()Z"))
        self.assertEqual(len(matches), 1)
        off, size, _proto = matches[0]
        self.assertEqual(size, 4)
        self.assertEqual(struct.unpack_from("<2H", c12_raw, off), (0x0012, 0x000F))
        buf = bytearray(c12_raw)
        struct.pack_into("<H", buf, off, 0x1012)
        dm.fix_header(buf)
        with self.assertRaisesRegex(ValueError, "G6"):
            fpm.verify_munch_algoup_dex(bytes(buf))

    def test_ksu_module_constants_v4(self) -> None:
        self.assertIn("version=v6.7.0002800-vili-test4", bcm.MODULE_PROP.splitlines())
        bcm.validate_system_prop(bcm.SYSTEM_PROP)
        for line in bcm.SYSTEM_PROP.splitlines():
            s = line.strip()
            if s and not s.startswith("#"):
                _k, v = s.split("=", 1)
                self.assertLessEqual(len(v), 91)
        self.assertIn("vendor_persist_camera_prop", bcm.SEPOLICY_RULE)
        self.assertIn("vendor_camera_sensor_prop", bcm.SEPOLICY_RULE)
        self.assertNotIn("vendor_file", bcm.SEPOLICY_RULE)
        for stale in ("priv_app_34", "priv_app_35", "priv_app_37"):
            self.assertNotIn(stale, bcm.SEPOLICY_RULE)

    def test_sphal_list_excludes_daemon_postproc_libs(self) -> None:
        import fnmatch
        sphal_txt = (
            Path(__file__).resolve().parent.parent
            / "camera"
            / "configs"
            / "vili_vendor_camera_sphal_libs.txt"
        ).read_text(encoding="utf-8")
        patterns = [l.strip() for l in sphal_txt.splitlines() if l.strip() and not l.lstrip().startswith("#")]
        for forbidden in ("libmialgoengine.so", "libcamerapostproc.so"):
            for pat in patterns:
                self.assertFalse(
                    fnmatch.fnmatch(forbidden, pat),
                    f"Daemon lib {forbidden} must not match sphal pattern {pat!r}",
                )

    def test_verify_apk_rejects_missing_file(self) -> None:
        with self.assertRaises(ValueError):
            fpm.verify_patched_apk(Path("/nonexistent/MiuiCamera.apk"), verify_sig=False)

    def test_lut_list_unique_and_nonempty(self) -> None:
        self.assertEqual(len(fpm.LUT_PNGS), 20)
        self.assertEqual(len(set(fpm.LUT_PNGS)), 20)
        self.assertTrue(all(n.endswith(".png") for n in fpm.LUT_PNGS))


if __name__ == "__main__":
    unittest.main(verbosity=2)
