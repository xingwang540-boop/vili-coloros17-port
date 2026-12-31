#!/usr/bin/env python3
"""Compile & sign static RRO overlay ViliFrameworkOverlay.apk with aapt2 + zipalign + apksigner."""
import shutil
import subprocess
import sys
from pathlib import Path


def build_apk(overlay_dir: Path, android_jar: Path, out_apk: Path) -> None:
    tmp_dir = Path("/tmp") / f"vili_rro_{out_apk.stem}"
    if tmp_dir.exists():
        shutil.rmtree(tmp_dir)
    tmp_dir.mkdir(parents=True)

    res_zip = tmp_dir / "res.zip"
    unaligned = tmp_dir / "unaligned.apk"
    aligned = tmp_dir / "aligned.apk"
    ks = tmp_dir / "overlay.jks"

    subprocess.run(["aapt2", "compile", "--dir", str(overlay_dir / "res"), "-o", str(res_zip)], check=True)
    subprocess.run(
        [
            "aapt2",
            "link",
            "-o",
            str(unaligned),
            "-I",
            str(android_jar),
            "--manifest",
            str(overlay_dir / "AndroidManifest.xml"),
            "--min-sdk-version",
            "35",
            "--target-sdk-version",
            "37",
            "--auto-add-overlay",
            str(res_zip),
        ],
        check=True,
    )
    subprocess.run(["zipalign", "-f", "-p", "4", str(unaligned), str(aligned)], check=True)
    subprocess.run(
        [
            "keytool",
            "-genkeypair",
            "-v",
            "-keystore",
            str(ks),
            "-alias",
            "vili",
            "-keyalg",
            "RSA",
            "-keysize",
            "2048",
            "-validity",
            "10000",
            "-storepass",
            "android",
            "-keypass",
            "android",
            "-dname",
            "CN=ViliPort,O=Community,C=HK",
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    out_apk.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "apksigner",
            "sign",
            "--ks",
            str(ks),
            "--ks-pass",
            "pass:android",
            "--key-pass",
            "pass:android",
            "--ks-key-alias",
            "vili",
            "--out",
            str(out_apk),
            str(aligned),
        ],
        check=True,
    )
    # apksigner writes a .idsig v4 signature sidecar file alongside out_apk; remove it so product/ stays spotless
    idsig = Path(str(out_apk) + ".idsig")
    idsig.unlink(missing_ok=True)
    print(f"Built signed static RRO overlay: {out_apk} ({out_apk.stat().st_size:,} bytes)")


def main() -> None:
    if len(sys.argv) != 5:
        raise SystemExit("Usage: build_vili_overlay.py <overlay_dir> <base_product_dir> <android_jar> <out_apk>")
    overlay_dir = Path(sys.argv[1])
    android_jar = Path(sys.argv[3])
    out_apk = Path(sys.argv[4])
    build_apk(overlay_dir, android_jar, out_apk)


if __name__ == "__main__":
    main()
