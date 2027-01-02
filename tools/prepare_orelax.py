"""Prepare the original O Relax APK. A verified local copy allows offline builds."""
import hashlib
import http.cookiejar
import os
from pathlib import Path
import sys
import tempfile
import urllib.request

# O Relax 2.2.35 (138), apksigner-verified v2/v3, signer SHA-256
# 64aafaf1d5bc9155a9e417a849e4f8eda1d0d1341667c28ed7c443c76f820b9a
# https://www.apkmirror.com/apk/oppo/oppo-relax/o-relax-2-2-35-release/o-relax-2-2-35-android-apk-download/
SHA256 = "c1e06f78ab5741973d3cf3bbbc8f9e4d04d31169c5f5e1809252adfc341bb125"
SIZE = 111748549
ORIGIN = "https://safeapkdownload.com"
PAGE = ORIGIN + "/apps/oppo-relax/"


def verify(path: Path) -> None:
    if path.is_symlink() or not path.is_file() or path.stat().st_size != SIZE:
        raise ValueError(f"invalid O Relax APK or length: {path}")
    digest = hashlib.sha256()
    with path.open("rb") as src:
        for block in iter(lambda: src.read(1024 * 1024), b""):
            digest.update(block)
    if digest.hexdigest() != SHA256:
        raise ValueError(f"O Relax SHA-256 mismatch: {path}")


def prepare(path: Path) -> None:
    if path.exists() or path.is_symlink():
        verify(path)
        return
    # Submit the public download form for this exact release. Do not use "latest".
    client = urllib.request.build_opener(
        urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    listing = urllib.request.Request(PAGE, headers={"User-Agent": "Mozilla/5.0"})
    with client.open(listing, timeout=30) as page:
        if b'value="407588"' not in page.read(1024 * 1024):
            raise ValueError("O Relax 2.2.35 is no longer listed at the mirror")
    request = urllib.request.Request(
        ORIGIN + "/download/", data=b"version_id=407588",
        headers={"Referer": PAGE, "Origin": ORIGIN})
    with tempfile.TemporaryDirectory(dir=path.parent) as td:
        tmp = Path(td) / "ORelax.apk"
        with client.open(request, timeout=60) as response, tmp.open("wb") as out:
            if not response.geturl().startswith("https://"):
                raise ValueError("insecure O Relax mirror redirect")
            for block in iter(lambda: response.read(1024 * 1024), b""):
                if out.tell() + len(block) > SIZE:
                    raise ValueError("oversized O Relax response")
                out.write(block)
        verify(tmp)
        os.replace(tmp, path)


if __name__ == "__main__":
    target = Path(sys.argv[1])
    try:
        prepare(target)
    except (ValueError, OSError) as exc:
        raise SystemExit(f"FAIL: {exc}. Supply verified O Relax 2.2.35 at {target}.")
    print("  [PASS] O Relax 2.2.35 APK SHA-256 verified")
