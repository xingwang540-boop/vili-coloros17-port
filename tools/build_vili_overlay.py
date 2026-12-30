#!/usr/bin/env python3
"""Merge vili's exact brightness arrays from base FrameworkOverlayVili.apk and compile ViliFrameworkOverlay.apk."""
import os
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

BRIGHTNESS_TAG_PREFIXES = (
    "config_autoBrightness",
    "config_screenBrightness",
    "config_displayWhiteBalance",
)


def merge_brightness_from_apk(base_product: Path, out_xml: Path) -> None:
    candidates = sorted(
        list(base_product.rglob("*Framework*Vili*.apk"))
        + list(base_product.rglob("*framework*vili*.apk"))
    )
    if not candidates:
        print("  WARNING: No FrameworkOverlayVili APK found in base product; using baseline config.xml")
        return

    src_apk = candidates[0]
    print(f"  Harvesting brightness arrays from: {src_apk}")
    dec_dir = Path("/tmp/vili_fw_overlay_dec")
    if dec_dir.exists():
        shutil.rmtree(dec_dir)

    subprocess.run(["apktool", "d", "-f", "-s", "-o", str(dec_dir), str(src_apk)], check=True)
    # Find config.xml or arrays.xml under res/values*
    merged_items = {}
    for xml_path in sorted((dec_dir / "res" / "values").glob("*.xml")):
        try:
            tree = ET.parse(xml_path)
            root = tree.getroot()
        except Exception:
            continue
        for child in root:
            nm = child.attrib.get("name", "")
            if any(nm.startswith(p) for p in BRIGHTNESS_TAG_PREFIXES):
                # Avoid importing conflicting screenBrightnessDoze if referencing missing private attrs
                raw_xml = ET.tostring(child, encoding="unicode")
                if "@android:" in raw_xml or "@*android:" in raw_xml:
                    continue
                merged_items[nm] = raw_xml

    if not merged_items:
        print("  WARNING: No brightness entries extracted from decoded FrameworkOverlayVili")
        return

    out_xml.write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n<resources>\n'
        + "\n".join("    " + v.strip() for v in merged_items.values())
        + "\n</resources>\n",
        encoding="utf-8",
    )
    print(f"  Merged {len(merged_items)} vili brightness config item(s) -> {out_xml}")


def build_apk(overlay_dir: Path, android_jar: Path, out_apk: Path) -> None:
    tmp_dir = Path("/tmp/vili_rro_build")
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
    print(f"Built signed static RRO overlay: {out_apk} ({out_apk.stat().st_size:,} bytes)")


def main() -> None:
    if len(sys.argv) != 5:
        raise SystemExit("Usage: build_vili_overlay.py <overlay_dir> <base_product_dir> <android_jar> <out_apk>")
    overlay_dir = Path(sys.argv[1])
    base_product = Path(sys.argv[2])
    android_jar = Path(sys.argv[3])
    out_apk = Path(sys.argv[4])

    # Copy overlay dir to temp so git working tree stays clean
    work_ov = Path("/tmp/vili_overlay_src")
    if work_ov.exists():
        shutil.rmtree(work_ov)
    shutil.copytree(overlay_dir, work_ov)
    merge_brightness_from_apk(base_product, work_ov / "res" / "values" / "brightness_vili.xml")
    build_apk(work_ov, android_jar, out_apk)


if __name__ == "__main__":
    main()
