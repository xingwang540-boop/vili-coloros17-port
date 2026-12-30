#!/usr/bin/env python3
"""Patch one method's bytecode inside a jar/apk, found by class + method name + prototype (no byte guessing).
  dexmethod.py show  <jar> <Lpkg/Class;> <method> [<proto>]            print insns (hex) of matching methods
  dexmethod.py patch <jar> <Lpkg/Class;> <method> <proto> <old> <new>   replace insns prefix old->new (hex, same length)
  dexmethod.py check <jar> <Lpkg/Class;> <method> <proto> <new>         exit 0 if insns start with new
<proto> is the dexdump-style descriptor, e.g. "()Z" or "(Landroid/view/DisplayAddress;Z)I".
Header checksums (SHA-1, adler32) are recomputed; stored zip entries stay 4-byte aligned."""
import hashlib, os, shutil, struct, sys, zipfile, zlib

def uleb(d, i):
    r = s = 0
    while True:
        b = d[i]; i += 1; r |= (b & 0x7f) << s; s += 7
        if b < 0x80: return r, i

class Dex:
    def __init__(self, d):
        self.d = d
        u = lambda o: struct.unpack_from("<I", d, o)[0]
        self.str_n, self.str_off = u(56), u(60); self.type_n, self.type_off = u(64), u(68)
        self.proto_n, self.proto_off = u(72), u(76); self.meth_n, self.meth_off = u(88), u(92)
        self.cls_n, self.cls_off = u(96), u(100)
    def s(self, i):
        o = struct.unpack_from("<I", self.d, self.str_off + 4 * i)[0]; _, o = uleb(self.d, o)
        return self.d[o:self.d.index(b"\0", o)].decode("utf-8", "replace")
    def t(self, i): return self.s(struct.unpack_from("<I", self.d, self.type_off + 4 * i)[0])
    def proto(self, i):
        o = self.proto_off + 12 * i; _, ret, poff = struct.unpack_from("<III", self.d, o)
        args = ""
        if poff:
            n = struct.unpack_from("<I", self.d, poff)[0]
            args = "".join(self.t(struct.unpack_from("<H", self.d, poff + 4 + 2 * k)[0]) for k in range(n))
        return "(%s)%s" % (args, self.t(ret))
    def method(self, i):
        c, p, n = struct.unpack_from("<HHI", self.d, self.meth_off + 8 * i)
        return self.t(c), self.s(n), self.proto(p)
    def find(self, cls, name, proto=None):
        """yield (insns_offset, insns_size_bytes) for matching methods"""
        for k in range(self.cls_n):
            o = self.cls_off + 32 * k
            if self.t(struct.unpack_from("<I", self.d, o)[0]) != cls: continue
            cdo = struct.unpack_from("<I", self.d, o + 24)[0]
            if not cdo: return
            i = cdo; sf, i = uleb(self.d, i); inf, i = uleb(self.d, i); dm, i = uleb(self.d, i); vm, i = uleb(self.d, i)
            for _ in range(sf + inf): _, i = uleb(self.d, i); _, i = uleb(self.d, i)
            idx = 0
            for k2 in range(dm + vm):
                if k2 == dm: idx = 0          # virtual_methods restart the method_idx diff chain
                di, i = uleb(self.d, i); _, i = uleb(self.d, i); code, i = uleb(self.d, i)
                idx += di
                c, n, p = self.method(idx)
                if n == name and (proto is None or p == proto) and code:
                    size = struct.unpack_from("<I", self.d, code + 12)[0] * 2
                    yield code + 16, size, p
            return

def fix_header(d):
    d[12:32] = hashlib.sha1(d[32:]).digest(); d[8:12] = struct.pack("<I", zlib.adler32(bytes(d[12:])) & 0xFFFFFFFF)

def hits(jar, cls, name, proto):
    z = zipfile.ZipFile(jar)
    for n in z.namelist():
        if not n.endswith(".dex"): continue
        d = z.read(n)
        if cls.encode() not in d: continue
        for off, size, p in Dex(d).find(cls, name, proto): yield n, d, off, size, p

def rewrite(jar, repl):
    zin = zipfile.ZipFile(jar); out = [(i, repl.get(i.filename) or zin.read(i)) for i in zin.infolist()]; zin.close()
    tmp = jar + ".new"
    with open(tmp, "wb") as f:
        zout = zipfile.ZipFile(f, "w")
        for info, data in out:
            zi = zipfile.ZipInfo(info.filename, info.date_time); zi.compress_type = info.compress_type
            zi.external_attr = info.external_attr; zi.create_system = info.create_system
            if zi.compress_type == zipfile.ZIP_STORED:
                zi.extra = b"\0" * ((4 - (f.tell() + 30 + len(info.filename.encode())) % 4) % 4)
            zout.writestr(zi, data)
        zout.close()
    with open(jar, "r+b") as f, open(tmp, "rb") as g: f.truncate(0); shutil.copyfileobj(g, f)
    os.remove(tmp)

def main(a):
    op, jar, cls, name = a[0], a[1], a[2], a[3]; proto = a[4] if len(a) > 4 else None
    found = list(hits(jar, cls, name, proto))
    if op == "show":
        for n, d, off, size, p in found: print(n, p, hex(off), d[off:off + size].hex())
        sys.exit(0 if found else 1)
    if len(found) != 1: sys.exit("%s.%s%s: expected 1 method, found %d" % (cls, name, proto, len(found)))
    n, d, off, size, p = found[0]
    if op == "check": sys.exit(0 if d[off:off + size].hex().startswith(a[5].lower()) else 1)
    old, new = bytes.fromhex(a[5]), bytes.fromhex(a[6])
    if len(old) != len(new): sys.exit("old and new must be the same length")
    if d[off:off + len(new)] == new: print("  already patched: %s.%s" % (cls, name)); return
    if d[off:off + len(old)] != old: sys.exit("%s.%s: insns %s do not start with %s" % (cls, name, d[off:off+size].hex(), old.hex()))
    b = bytearray(d); b[off:off + len(new)] = new; fix_header(b); rewrite(jar, {n: bytes(b)})
    print("  %s %s.%s%s patched" % (os.path.basename(jar), cls, name, p))

if __name__ == "__main__": main(sys.argv[1:])
