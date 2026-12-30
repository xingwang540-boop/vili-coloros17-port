#!/usr/bin/env python3
"""property_contexts conflicts, as init's property_info_serializer rejects them: one name (exact or prefix) listed
twice with a different context or type. init then cannot build /dev/__properties__/property_info and aborts before
early-init (phone goes to fastboot). Seen with the N3 Flip (MediaTek system_ext) on the razr's Qualcomm vendor.
  check: propctx_check.py <file>...                  (init order: plat, system_ext, product, vendor, odm)
  fix:   propctx_check.py --drop <target> <ref>...    remove target lines that conflict with the ref files (vendor wins)"""
import sys

def entries(f):
    for ln in open(f, errors='replace'):
        p = ln.split('#')[0].split()
        if len(p) < 2: continue
        kind = 'exact' if len(p) > 2 and p[2] == 'exact' else 'prefix'
        typ = ' '.join(p[3:]) if len(p) > 2 and p[2] in ('exact', 'prefix') else ' '.join(p[2:])
        yield ln, (p[0], kind), (p[1], typ)

if sys.argv[1] == '--drop':
    tgt, refs = sys.argv[2], sys.argv[3:]
    ref = {k: v for r in refs for _, k, v in entries(r)}
    keep, drop = [], []
    for ln in open(tgt, errors='replace'):
        p = ln.split('#')[0].split()
        if len(p) >= 2:
            kind = 'exact' if len(p) > 2 and p[2] == 'exact' else 'prefix'
            typ = ' '.join(p[3:]) if len(p) > 2 and p[2] in ('exact', 'prefix') else ' '.join(p[2:])
            k = (p[0], kind)
            if k in ref and ref[k] != (p[1], typ): drop.append(ln.strip()); continue
        keep.append(ln)
    open(tgt, 'w').write(''.join(keep))
    for d in drop: print("  dropped:", d)
    print(f"  {len(drop)} conflicting line(s) removed from {tgt.split('/')[-1]}"); sys.exit(0)

seen, bad = {}, 0
for f in sys.argv[1:]:
    for _, k, v in entries(f):
        if k in seen and seen[k][:2] != v:
            bad += 1; print(f"CONFLICT {k[1]} {k[0]}: {seen[k][0]} {seen[k][1]} ({seen[k][2]}) vs {v[0]} {v[1]} ({f.split('/')[-1]})")
        seen.setdefault(k, v + (f.split('/')[-1],))
print(f"{len(seen)} entries, {bad} conflicts"); sys.exit(1 if bad else 0)
