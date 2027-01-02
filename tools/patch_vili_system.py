#!/usr/bin/env python3
"""Apply or verify the vili system permission and Codec2 overrides in place."""
import argparse
from pathlib import Path
import re
import xml.etree.ElementTree as ET

PACKAGE = "com.qualcomm.qti.cne"
PERMISSION = "android.permission.CONNECTIVITY_USE_RESTRICTED_NETWORKS"
CODEC = "debug.stagefright.ccodec"
MIUI_CAMERA_PKG = "com.android.camera"
CAMERA_LIST_KEYS = (
    "persist.vendor.camera.privapp.list",
    "persist.camera.privapp.list",
    "vendor.camera.aux.packagelist",
)
MIUI_CAMERA_FIXED_PROPS = (
    ("ro.com.google.lens.oem_camera_package", MIUI_CAMERA_PKG),
    ("ro.miui.notch", "1"),
    ("ro.product.mod_device", "vili_global"),
    ("ro.miui.ui.version.code", "816"),
    ("ro.miui.ui.version.name", "V816"),
)


def cne_xml(text: str) -> str:
    root = ET.fromstring(text)
    if root.tag != "permissions":
        raise ValueError("Expected a permissions document")
    nodes = root.findall(f"./privapp-permissions[@package='{PACKAGE}']")
    if nodes:
        if len(nodes) != 1 or [(p.tag, p.get("name")) for p in nodes[0]] != [("permission", PERMISSION)]:
            raise ValueError("Unexpected CNE allowlist, review the new donor")
        return text
    # Keep donor comments and unrelated entries byte-for-byte.
    i = text.rfind("</permissions>")
    if i < 0:
        raise ValueError("Missing permissions end tag")
    entry = (f'    <privapp-permissions package="{PACKAGE}">\n'
             f'        <permission name="{PERMISSION}"/>\n'
             '    </privapp-permissions>\n')
    return text[:i] + entry + text[i:]


def codec_prop(text: str) -> str:
    lines = text.splitlines(keepends=True)
    assignment = re.compile(r"^\s*debug\.stagefright\.ccodec\s*\??=")
    out = [line for line in lines if not assignment.match(line) and
           line.strip() != "#Property to enable Codec2 for audio and OMX for Video"]
    return "".join(out).rstrip("\n") + f"\n{CODEC}=4\n"


def camera_prop(text: str) -> str:
    text = codec_prop(text)
    fixed_keys = {k for k, _ in MIUI_CAMERA_FIXED_PROPS}
    list_key_set = set(CAMERA_LIST_KEYS)
    seen_lists: set[str] = set()
    out: list[str] = []
    for raw in text.splitlines():
        if "=" in raw and not raw.lstrip().startswith("#"):
            key, val = raw.split("=", 1)
            k = key.strip()
            if k in fixed_keys:
                continue
            if k in list_key_set:
                if k in seen_lists:
                    continue
                seen_lists.add(k)
                items = [x.strip() for x in val.split(",") if x.strip()]
                if MIUI_CAMERA_PKG not in items:
                    items.append(MIUI_CAMERA_PKG)
                out.append(f"{k}={','.join(items)}")
                continue
        out.append(raw)
    for k in CAMERA_LIST_KEYS:
        if k not in seen_lists:
            out.append(f"{k}={MIUI_CAMERA_PKG}")
    for k, v in MIUI_CAMERA_FIXED_PROPS:
        out.append(f"{k}={v}")
    return "\n".join(out) + "\n"


def patch(system: Path, check: bool) -> None:
    changes = []
    for rel, transform in (("etc/permissions/privapp-permissions-qti.xml", cne_xml),
                           ("build.prop", camera_prop)):
        path = system / rel
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Expected regular file: {path}")
        original = path.read_bytes()
        new = transform(original.decode("utf-8"))
        if transform(new) != new:
            raise ValueError(f"Non-idempotent patch: {rel}")
        if new.encode() != original:
            if check:
                raise ValueError(f"Missing or incorrect vili override: {rel}")
            changes.append((path, new.encode()))
    for path, data in changes:
        with path.open("r+b") as f:
            f.write(data)
            f.truncate()
    print(f"[PASS] CNE allowlist, Codec2=4 and MiuiCamera props (updated {len(changes)} files)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("system", type=Path, help="directory containing system build.prop")
    args = parser.parse_args()
    try:
        patch(args.system, args.check)
    except (OSError, ET.ParseError, ValueError) as error:
        raise SystemExit(f"FAIL: {error}")
