#!/usr/bin/env python3
"""Offline unit tests for tools/install_delapps_dirty.py (no real device modifications)."""
from __future__ import annotations

import io
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import install_delapps_dirty as mod  # noqa: E402
from verify_rom_offline import check_del_apps  # noqa: E402


def build_axml_manifest(package_name: str, utf8: bool = False) -> bytes:
    """Build a minimal valid Android Binary XML (AXML) `<manifest package=\"...\">`."""
    strings = ["manifest", "package", package_name]
    encoded_entries = bytearray()
    offsets: list[int] = []
    for s in strings:
        offsets.append(len(encoded_entries))
        if utf8:
            b = s.encode("utf-8")
            encoded_entries.extend(bytes([len(s), len(b)]))
            encoded_entries.extend(b)
            encoded_entries.append(0)
        else:
            b = s.encode("utf-16le")
            encoded_entries.extend(struct.pack("<H", len(s)))
            encoded_entries.extend(b)
            encoded_entries.extend(b"\x00\x00")
    while len(encoded_entries) % 4:
        encoded_entries.append(0)

    hdr_size = 28
    strings_start = hdr_size + len(offsets) * 4
    flags = (1 << 8) if utf8 else 0
    pool_total = strings_start + len(encoded_entries)
    pool = struct.pack(
        "<HHIIIIII",
        0x0001,  # RES_STRING_POOL_TYPE
        hdr_size,
        pool_total,
        len(strings),
        0,
        flags,
        strings_start,
        0,
    )
    for off in offsets:
        pool += struct.pack("<I", off)
    pool += bytes(encoded_entries)

    # RES_XML_START_ELEMENT_TYPE (0x0102)
    attr = struct.pack(
        "<IIIHBBI",
        0xFFFFFFFF,  # ns
        1,           # name = "package"
        2,           # rawValue = package_name
        8,           # tv_size
        0,           # tv_res0
        0x03,        # TYPE_STRING
        2,           # tv_data = package_name
    )
    elem_ext = struct.pack(
        "<IIHHHHHH",
        0xFFFFFFFF,  # ns
        0,           # name = "manifest"
        20,          # attributeStart
        20,          # attributeSize
        1,           # attributeCount
        0, 0, 0,     # idIndex, classIndex, styleIndex
    )
    elem_hdr_size = 16
    elem_total = elem_hdr_size + len(elem_ext) + len(attr)
    elem = struct.pack("<HHIII", 0x0102, elem_hdr_size, elem_total, 1, 0xFFFFFFFF) + elem_ext + attr

    total = 8 + len(pool) + len(elem)
    return struct.pack("<HHI", 0x0003, 8, total) + pool + elem


def write_fake_apk(path: Path, manifest_bytes: bytes) -> None:
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("AndroidManifest.xml", manifest_bytes)


class FakeAdbEnv:
    def __init__(self, initial_installed: set[str], apk_packages: dict[str, str], corrupt: set[str] | None = None):
        self.installed = set(initial_installed)
        self.apk_packages = dict(apk_packages)
        self.corrupt = set(corrupt or set())
        self.install_calls: list[str] = []

    def run_adb(self, adb, serial, *args, check=False):
        if args == ("get-state",):
            return subprocess.CompletedProcess([], 0, "device\n", "")
        if args[0] == "shell" and args[1].startswith("find /my_stock/del-app/"):
            for app in mod.DEL_APPS:
                if f"/my_stock/del-app/{app} " in args[1]:
                    return subprocess.CompletedProcess([], 0, f"12345 /my_stock/del-app/{app}/{app}.apk\n", "")
            return subprocess.CompletedProcess([], 0, "", "")
        if args == ("shell", "cmd package list packages --user 0"):
            out = "".join(f"package:{p}\n" for p in sorted(self.installed))
            return subprocess.CompletedProcess([], 0, out, "")
        if args[0] == "pull":
            remote, local = args[1], Path(args[2])
            app = remote.split("/")[3]
            if app in self.corrupt:
                write_fake_apk(local, b"not-valid-axml")
            else:
                write_fake_apk(local, build_axml_manifest(self.apk_packages[app], utf8=(app == "Melody")))
            return subprocess.CompletedProcess([], 0, "pulled\n", "")
        if args[0] == "install":
            apk_name = Path(args[-1]).name
            app = apk_name.split("_", 1)[0]
            self.install_calls.append(app)
            self.installed.add(self.apk_packages[app])
            return subprocess.CompletedProcess([], 0, "Success\n", "")
        raise AssertionError(f"Unexpected adb args: {args}")


class TestInstallDelAppsDirty(unittest.TestCase):
    def test_known_packages_match_manifest_audit(self):
        self.assertEqual(mod.KNOWN_PACKAGES["Melody"], "com.oplus.melody")
        self.assertEqual(mod.KNOWN_PACKAGES["OplusDocumentsReader"], "andes.oplus.documentsreader")
        self.assertNotIn("Gamecenter", mod.DEL_APPS)
        self.assertEqual(mod.KNOWN_PACKAGES["OPPOStore"], "com.oppo.store")
        self.assertEqual(mod.KNOWN_PACKAGES["ORelax"], "com.coloros.relax")
        self.assertNotIn("OPBreathMode", mod.DEL_APPS)
        self.assertEqual(set(mod.KNOWN_PACKAGES.keys()), set(mod.DEL_APPS))

    def test_axml_parser_utf16_and_utf8(self):
        self.assertEqual(mod.parse_axml_package_name(build_axml_manifest("com.oplus.melody", utf8=False)), "com.oplus.melody")
        self.assertEqual(
            mod.parse_axml_package_name(build_axml_manifest("andes.oplus.documentsreader", utf8=True)),
            "andes.oplus.documentsreader",
        )

    def test_build_gate_rejects_missing_or_substituted_apk(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for app, pkg in mod.KNOWN_PACKAGES.items():
                (root / app).mkdir()
                write_fake_apk(root / app / (app + ".apk"), build_axml_manifest(pkg))
            with mock.patch("verify_rom_offline.verify_orelax") as verify:
                check_del_apps(root)
                verify.assert_called_once_with(root / "ORelax/ORelax.apk")
            store = root / "OPPOStore/OPPOStore.apk"
            store.unlink()
            with self.assertRaisesRegex(SystemExit, "OPPOStore"):
                check_del_apps(root)
            write_fake_apk(store, build_axml_manifest("com.heytap.market"))
            with self.assertRaisesRegex(SystemExit, "com.oppo.store"):
                check_del_apps(root)

    def test_real_cached_apks_if_present(self):
        scratch = Path(r"C:\Users\Andy\.gemini\antigravity\brain\6e12d7ff-e8e8-4016-bd7c-cac779735c53\scratch\fix8_audit")
        for apk_name, expected in [
            ("AudioEffectCenter.apk", "com.oplus.audio.effectcenter"),
            ("Battery.apk", "com.oplus.battery"),
        ]:
            p = scratch / apk_name
            if p.is_file():
                with mock.patch("shutil.which", return_value=None):
                    self.assertEqual(mod.resolve_apk_package(p), expected)

    def test_all_installed_skips_all(self):
        env = FakeAdbEnv(set(mod.KNOWN_PACKAGES.values()), mod.KNOWN_PACKAGES)
        with mock.patch.object(mod, "run_adb", side_effect=env.run_adb), mock.patch("shutil.which", return_value=None):
            buf = io.StringIO()
            with mock.patch("sys.stdout", buf):
                self.assertEqual(mod.main(["--check"]), 0)
            n = len(mod.DEL_APPS)
            self.assertIn(f"{n}/{n} del-app dirs present, {n}/{n} installed in user 0", buf.getvalue())
            self.assertEqual(mod.main(["--install", "all"]), 0)
            self.assertEqual(env.install_calls, [])

    def test_none_installed_and_rerun_idempotent(self):
        env = FakeAdbEnv(set(), mod.KNOWN_PACKAGES)
        with mock.patch.object(mod, "run_adb", side_effect=env.run_adb), mock.patch("shutil.which", return_value=None):
            self.assertEqual(mod.main(["--install", "all"]), 0)
            self.assertEqual(env.install_calls, list(mod.DEL_APPS))
            env.install_calls.clear()
            self.assertEqual(mod.main(["--install", "all"]), 0)
            self.assertEqual(env.install_calls, [])

    def test_partial_installed_with_wrong_headset_pkg(self):
        # Simulate another headset app (`com.heytap.headset`) installed, NOT `com.oplus.melody`.
        initial = {"com.heytap.headset", "com.oplus.documentsreader", "com.heytap.health", "com.coloros.shortcuts"}
        env = FakeAdbEnv(initial, mod.KNOWN_PACKAGES)
        with mock.patch.object(mod, "run_adb", side_effect=env.run_adb), mock.patch("shutil.which", return_value=None):
            self.assertEqual(mod.main(["--install", "all"]), 0)
            self.assertIn("Melody", env.install_calls)
            self.assertIn("OplusDocumentsReader", env.install_calls)
            self.assertNotIn("Health", env.install_calls)
            self.assertNotIn("Shortcuts", env.install_calls)

    def test_mismatch_and_corrupt_manifest_refused(self):
        bad_pkgs = dict(mod.KNOWN_PACKAGES)
        bad_pkgs["Melody"] = "com.evil.wrongpkg"
        env1 = FakeAdbEnv(set(), bad_pkgs)
        with mock.patch.object(mod, "run_adb", side_effect=env1.run_adb), mock.patch("shutil.which", return_value=None):
            with self.assertRaises(SystemExit) as ctx:
                mod.main(["--install", "Melody"])
            self.assertIn("refusing blind install", str(ctx.exception))
            self.assertEqual(env1.install_calls, [])

        env2 = FakeAdbEnv(set(), mod.KNOWN_PACKAGES, corrupt={"Melody"})
        with mock.patch.object(mod, "run_adb", side_effect=env2.run_adb), mock.patch("shutil.which", return_value=None):
            with self.assertRaises(SystemExit) as ctx:
                mod.main(["--install", "Melody"])
            self.assertIn("refusing to install", str(ctx.exception))
            self.assertEqual(env2.install_calls, [])


if __name__ == "__main__":
    unittest.main()
