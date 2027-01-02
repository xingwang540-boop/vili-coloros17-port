#!/usr/bin/env python3
"""Download & extract OnePlus 13 ColorOS 17 (PJZ110_17.0.0.103(CN01)) donor partitions.

Uses fishing-agents/oplus-ota (Component OTA v3 protocol) to get a fresh signed downloadCheck URL,
downloads via nirupha/oplus-ota (curl --http1.1 parallel range download + MD5 verify),
extracts only needed partitions via payload-dumper-go, and deletes donor.zip immediately to free SSD.
"""
import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

from oplus_ota import protocol

NEEDED_PARTS = [
    "system",
    "system_ext",
    "product",
    "my_product",
    "my_manifest",
    "my_stock",
    "my_region",
    "my_heytap",
    "my_bigball",
    "my_carrier",
    "my_engineering",
]

# Query order: exact PJZ110_17.0.0.103(CN01) manual channel first, then taste fallback if retired.
QUERIES = [
    ("PJZ110", "PJZ110NV97_11.F.01_0001_100001010000", "CN", "NV97", 17, "manual", False),
    ("PJZ110", "PJZ110NV97_11.F.01_0001_100001010000", "CN", "NV97", 17, "taste", False),
    ("PJZ110", "PJZ110NV97_11.F.01_0001_100001010000", "CN", "NV97", 17, "taste", True),
]


def main() -> None:
    work_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/work")
    donor_zip = work_dir / "donor" / "donor.zip"
    donor_img = work_dir / "donor" / "img"
    donor_zip.parent.mkdir(parents=True, exist_ok=True)
    donor_img.mkdir(parents=True, exist_ok=True)

    repo_root = Path(__file__).resolve().parent.parent
    oplus_dl = repo_root / "tools" / "oplus-ota"

    pkg = None
    last_err = None
    for q in QUERIES:
        try:
            print(f"Querying OPPO CN OTA server: model={q[0]} mode={q[5]} beta={q[6]} ...")
            cand = protocol.query(*q)
            print(f"  FOUND: {cand.version} | {cand.android} | {cand.size:,} bytes | md5={cand.md5}")
            pkg = cand
            break
        except Exception as e:
            print(f"  miss: {e}")
            last_err = e

    if pkg is None:
        raise SystemExit(f"ERROR: Could not resolve PJZ110 Android 17 donor OTA: {last_err}")

    (donor_zip.parent / "donor_meta.txt").write_text(
        f"version={pkg.version}\n"
        f"ota_version={pkg.ota_version}\n"
        f"android={pkg.android}\n"
        f"security_patch={pkg.security_patch}\n"
        f"size={pkg.size}\n"
        f"md5={pkg.md5}\n",
        encoding="utf-8",
    )

    print(f"Downloading donor OTA -> {donor_zip} ...")
    subprocess.run(
        ["python3", str(oplus_dl), "-j", "16", "-d", str(donor_zip.parent), "-o", donor_zip.name, pkg.url],
        check=True,
    )

    # OTA-03: verify donor_zip MD5 against OTA metadata before extracting payload.bin.
    if pkg.md5:
        h = hashlib.md5()
        with open(donor_zip, "rb") as f:
            while True:
                chunk = f.read(1 << 20)
                if not chunk:
                    break
                h.update(chunk)
        got_md5 = h.hexdigest().lower()
        exp_md5 = pkg.md5.strip().lower()
        if got_md5 != exp_md5:
            donor_zip.unlink(missing_ok=True)
            raise SystemExit(f"ERROR: donor.zip MD5 mismatch (got {got_md5}, expected {exp_md5}); removed corrupt file")
        print(f"  [PASS] donor.zip MD5 verified: {got_md5}")

    print(f"Extracting payload.bin partitions via payload-dumper-go -> {donor_img} ...")
    parts_arg = ",".join(NEEDED_PARTS)
    pdg_bin = shutil.which("payload-dumper-go")
    if not pdg_bin:
        raise SystemExit("ERROR: payload-dumper-go not found in PATH")

    subprocess.run(
        [pdg_bin, "-p", parts_arg, "-o", str(donor_img), "-c", str(os.cpu_count() or 4), str(donor_zip)],
        check=True,
    )

    # Free ~9.3 GB immediately after extracting partitions
    donor_zip.unlink(missing_ok=True)
    parts_tmp = donor_zip.parent / f"{donor_zip.name}.parts"
    if parts_tmp.exists():
        shutil.rmtree(parts_tmp, ignore_errors=True)

    missing = [p for p in NEEDED_PARTS if not (donor_img / f"{p}.img").is_file()]
    if missing:
        raise SystemExit(f"ERROR: Missing extracted donor partitions: {missing}")

    print("All donor partitions extracted cleanly:")
    total = 0
    for p in NEEDED_PARTS:
        sz = (donor_img / f"{p}.img").stat().st_size
        total += sz
        print(f"  {p:16s}: {sz:>13,d} bytes ({sz/1048576:7.1f} MiB)")
    print(f"  TOTAL donor raw : {total/1073741824:.2f} GiB")


if __name__ == "__main__":
    main()
