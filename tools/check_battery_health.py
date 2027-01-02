#!/usr/bin/env python3
"""Strictly read-only battery health & power_supply diagnostic tool for Xiaomi 11T Pro (vili).

Never modifies settings, sysfs, charging limits, or OEM authentication state.
Explicitly distinguishes:
  - Official Android Health HAL `batteryStateOfHealth` (0 = unavailable, NOT 0% health)
  - Non-OEM estimated capacity ratio (`charge_full / charge_full_design`)
  - Potential gauge ambiguity when `charge_counter == charge_full`
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

SYSFS_KEYS = (
    "status",
    "capacity",
    "charge_counter",
    "charge_full",
    "charge_full_design",
    "cycle_count",
    "voltage_now",
    "current_now",
    "temp",
    "health",
)


def default_adb() -> str:
    repo = Path(__file__).resolve().parent.parent
    local = repo / "ROM_成品_一鍵刷機包" / "platform-tools" / ("adb.exe" if sys.platform == "win32" else "adb")
    if local.is_file():
        return str(local)
    return shutil.which("adb") or "adb"


def adb_shell_root(adb: str, serial: str | None, cmd: str) -> str:
    full = [adb]
    if serial:
        full.extend(["-s", serial])
    # Pass a single-quoted shell command string so adb's outer sh does not expand $(...) before su runs.
    quoted = cmd.replace("'", "'\"'\"'")
    full.extend(["shell", f"su -c '{quoted}'"])
    r = subprocess.run(full, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15)
    return r.stdout.strip()


def parse_kv(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if "=" in line:
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def parse_health_hal(text: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    for key in (
        "batteryFullChargeUah",
        "batteryFullChargeDesignCapacityUah",
        "batteryCycleCount",
        "batteryStateOfHealth",
    ):
        m = re.search(rf"\b{key}\s*[:=]\s*(-?\d+)", text)
        if m:
            fields[key] = m.group(1)
    return fields


def to_int(val: str | None) -> int | None:
    if val is None:
        return None
    try:
        return int(val)
    except ValueError:
        return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--adb", default=default_adb(), help="Path to adb binary")
    ap.add_argument("--serial", default=None, help="Target device serial")
    args = ap.parse_args()

    sysfs_cmd = "; ".join(f"echo {k}=$(cat /sys/class/power_supply/battery/{k} 2>/dev/null)" for k in SYSFS_KEYS)
    sysfs = parse_kv(adb_shell_root(args.adb, args.serial, sysfs_cmd))
    hal_raw = adb_shell_root(args.adb, args.serial, "dumpsys android.hardware.health.IHealth/default 2>/dev/null; dumpsys battery 2>/dev/null")
    hal = parse_health_hal(hal_raw)

    print("=== Xiaomi 11T Pro (vili) Battery Health Report (read-only) ===")
    print("Standard /sys/class/power_supply/battery:")
    for k in SYSFS_KEYS:
        print(f"  {k:20s}: {sysfs.get(k, '(missing)')}")

    print("\nAndroid Health HAL / BatteryService:")
    soh = to_int(hal.get("batteryStateOfHealth"))
    if soh is None:
        print("  batteryStateOfHealth             : (not reported by dump)")
    elif soh <= 0:
        print(f"  batteryStateOfHealth             : {soh} (UNAVAILABLE — do NOT display as {soh}% health)")
    else:
        print(f"  batteryStateOfHealth             : {soh}%")

    cf = to_int(sysfs.get("charge_full")) or to_int(hal.get("batteryFullChargeUah"))
    cfd = to_int(sysfs.get("charge_full_design")) or to_int(hal.get("batteryFullChargeDesignCapacityUah"))
    cc = to_int(sysfs.get("charge_counter"))
    cyc = to_int(sysfs.get("cycle_count")) or to_int(hal.get("batteryCycleCount"))
    temp = to_int(sysfs.get("temp"))
    volt = to_int(sysfs.get("voltage_now"))

    if cf and cfd and cfd > 0:
        ratio = (cf / cfd) * 100.0
        print(f"\nNon-OEM capacity ratio estimate (NOT OEM-certified SOH):")
        print(f"  charge_full / charge_full_design : {cf:,} / {cfd:,} uAh = {ratio:.2f}%")
        if cyc is not None:
            print(f"  cycle_count                      : {cyc}")
        if temp is not None:
            print(f"  temperature                      : {temp / 10.0:.1f} C")
        if volt is not None:
            print(f"  voltage_now (dual-cell pack)     : {volt / 1_000_000.0:.3f} V")
        if cc is not None and cc == cf:
            print(
                "\n  [WARN] charge_counter == charge_full at this instant. Re-check at partial SOC "
                "(e.g. 50% discharging and after full recharge) to confirm charge_full does not track "
                "remaining charge before trusting this ratio."
            )
    else:
        print("\nNon-OEM capacity ratio estimate: unavailable (missing charge_full or charge_full_design)")

    print("\nNote: ColorOS UIsohValue() intentionally returns -1 when Oplus ICharger is absent "
          "(no forged OEM authentication, no false LowBatteryHealth thermal throttling).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
