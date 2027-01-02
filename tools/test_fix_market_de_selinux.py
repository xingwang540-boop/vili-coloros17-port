#!/usr/bin/env python3
"""Offline unit tests for tools/fix_market_de_selinux.py safety guards."""
from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fix_market_de_selinux as mod  # noqa: E402


def make_fake_adb(
    pm_path: str = "package:/my_stock/priv-app/KeKeMarket/KeKeMarket.apk",
    ce_line: str = "10359 10359 100 directory u:object_r:privapp_data_file:s0:c512,c768",
    de_line: str = "10359 10359 26444 directory u:object_r:app_data_file:s0:c103,c257,c512,c768",
):
    relabelled = {"done": False}
    commands: list[str] = []

    def fake(adb, serial, cmd):
        commands.append(cmd)
        if cmd.startswith("pm path "):
            return subprocess.CompletedProcess([], 0, pm_path + "\n", "")
        if f"stat -c '%u %g %i %F %C' {mod.CE_DIR}" in cmd:
            return subprocess.CompletedProcess([], 0, ce_line + "\n", "")
        if f"stat -c '%u %g %i %F %C' {mod.DE_DIR}" in cmd:
            line = de_line
            if relabelled["done"]:
                line = line.replace("u:object_r:app_data_file:s0:c103,c257,c512,c768", mod.EXPECTED_CE_CTX)
            return subprocess.CompletedProcess([], 0, line + "\n", "")
        if "find " in cmd and "-maxdepth 1" in cmd:
            ctx = mod.EXPECTED_CE_CTX if relabelled["done"] else "u:object_r:app_data_file:s0:c103,c257,c512,c768"
            return subprocess.CompletedProcess([], 0, f"{ctx} {mod.DE_DIR}\n{ctx} {mod.DE_DIR}/cache\n", "")
        if "dmesg |" in cmd:
            return subprocess.CompletedProcess([], 0, "", "")
        if cmd.startswith("chcon -R "):
            relabelled["done"] = True
            return subprocess.CompletedProcess([], 0, "", "")
        if "grep -v " in cmd:
            return subprocess.CompletedProcess([], 0, "", "")
        raise AssertionError(f"Unexpected cmd: {cmd}")

    return fake, commands


class TestFixMarketDeSelinux(unittest.TestCase):
    def test_refuses_apply_without_confirm(self):
        with self.assertRaises(SystemExit) as ctx:
            mod.main(["--apply"])
        self.assertIn("--confirm-relabel-market-de", str(ctx.exception))

    def test_refuses_wrong_ce_context(self):
        fake, cmds = make_fake_adb(ce_line="10359 10359 100 directory u:object_r:app_data_file:s0:c512,c768")
        with mock.patch.object(mod, "adb_shell_root", side_effect=fake):
            with self.assertRaises(SystemExit) as ctx:
                mod.main(["--apply", mod.CONFIRM_FLAG])
            self.assertIn("CE_DIR context", str(ctx.exception))
            self.assertFalse(any(c.startswith("chcon") for c in cmds))

    def test_refuses_uid_mismatch(self):
        fake, cmds = make_fake_adb(
            de_line="10999 10999 26444 directory u:object_r:app_data_file:s0:c103,c257,c512,c768"
        )
        with mock.patch.object(mod, "adb_shell_root", side_effect=fake):
            with self.assertRaises(SystemExit) as ctx:
                mod.main(["--apply", mod.CONFIRM_FLAG])
            self.assertIn("uid", str(ctx.exception).lower())
            self.assertFalse(any(c.startswith("chcon") for c in cmds))

    def test_refuses_symlink_de_dir(self):
        fake, cmds = make_fake_adb(
            de_line="10359 10359 26444 symbolic link u:object_r:app_data_file:s0:c103,c257,c512,c768"
        )
        with mock.patch.object(mod, "adb_shell_root", side_effect=fake):
            with self.assertRaises(SystemExit) as ctx:
                mod.main(["--apply", mod.CONFIRM_FLAG])
            self.assertIn("not a real directory", str(ctx.exception))
            self.assertFalse(any(c.startswith("chcon") for c in cmds))

    def test_apply_relabels_only_de_dir_and_verifies(self):
        fake, cmds = make_fake_adb()
        with mock.patch.object(mod, "adb_shell_root", side_effect=fake):
            self.assertEqual(mod.main(["--apply", mod.CONFIRM_FLAG]), 0)
        chcons = [c for c in cmds if c.startswith("chcon")]
        self.assertEqual(chcons, [f"chcon -R {mod.EXPECTED_CE_CTX} {mod.DE_DIR}"])
        self.assertFalse(any("pm clear" in c or "restorecon" in c or "rm " in c for c in cmds))


if __name__ == "__main__":
    unittest.main()
