#!/usr/bin/env python3
"""Apply or verify the vili system permission and Codec2 overrides in place."""
import argparse
from pathlib import Path
import re
import xml.etree.ElementTree as ET

PACKAGE = "com.qualcomm.qti.cne"
PERMISSION = "android.permission.CONNECTIVITY_USE_RESTRICTED_NETWORKS"
CODEC = "debug.stagefright.ccodec"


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


def patch(system: Path, check: bool) -> None:
    changes = []
    for rel, transform in (("etc/permissions/privapp-permissions-qti.xml", cne_xml),
                           ("build.prop", codec_prop)):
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
    print(f"[PASS] CNE allowlist and Codec2=4 (updated {len(changes)} files)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("system", type=Path, help="directory containing system build.prop")
    args = parser.parse_args()
    try:
        patch(args.system, args.check)
    except (OSError, ET.ParseError, ValueError) as error:
        raise SystemExit(f"FAIL: {error}")
