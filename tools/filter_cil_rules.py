#!/usr/bin/env python3
"""Filter custom SELinux CIL rules against actually declared identifiers in the merged policy.

Prevents secilc compile aborts if a specific vendor/donor build lacks a type/attribute like
`oiface`, `vendor_sysfs_kgsl`, `oppo_fingerprint_prop`, `priv_app_36`, etc.
"""
import re
import sys
from pathlib import Path

DECL_RE = re.compile(
    r"^\s*\((?:type|typeattribute|typealias|roletype|role|class|user)\s+([^\s()]+)"
)
IDENT_RE = re.compile(r"\((allow|allowx|auditallow|dontaudit|typepermissive)\s+([^\s()]+)(?:\s+([^\s()]+))?")


def collect_declared(cil_paths: list[Path]) -> set[str]:
    declared = set()
    for p in cil_paths:
        if not p.is_file():
            continue
        for line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
            line_clean = line.split(";", 1)[0]
            m = DECL_RE.match(line_clean)
            if m:
                declared.add(m.group(1))
    return declared


def main() -> None:
    if len(sys.argv) < 4:
        raise SystemExit("Usage: filter_cil_rules.py <custom_rules.cil> <out_rules.cil> <ref1.cil> [ref2.cil ...]")
    src = Path(sys.argv[1])
    dst = Path(sys.argv[2])
    refs = [Path(x) for x in sys.argv[3:]]
    declared = collect_declared(refs)
    print(f"filter_cil_rules: collected {len(declared)} declared identifiers from {len(refs)} CIL files")

    kept = []
    skipped = []
    for raw in src.read_text(encoding="utf-8").splitlines():
        s = raw.strip()
        if not s or s.startswith(";"):
            kept.append(raw)
            continue
        m = IDENT_RE.match(s)
        if not m:
            kept.append(raw)
            continue
        kw = m.group(1)
        t1 = m.group(2)
        t2 = m.group(3)
        needed = [t1] if kw == "typepermissive" else [t1, t2]
        # Note: handle 'self' target keyword in SELinux CIL
        missing = [t for t in needed if t and t != "self" and t not in declared]
        if missing:
            skipped.append((s, missing))
            kept.append(f"; SKIPPED (missing {missing}): {raw}")
        else:
            kept.append(raw)

    dst.write_text("\n".join(kept) + "\n", encoding="utf-8")
    print(f"filter_cil_rules: wrote {dst} ({len(skipped)} rule(s) skipped due to missing type/attr)")
    for rule, miss in skipped:
        print(f"  SKIP {miss}: {rule}")


if __name__ == "__main__":
    main()
