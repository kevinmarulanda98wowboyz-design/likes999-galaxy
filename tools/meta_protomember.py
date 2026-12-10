"""Extrae el ProtoMember(n) de un campo desde global-metadata.dat v31."""
import struct
import sys

data = open(sys.argv[1], "rb").read()
sanity, version = struct.unpack_from("<Ii", data, 0)
assert sanity == 0xFAB11BAF, hex(sanity)
assert version == 31, version

u32 = lambda o: struct.unpack_from("<I", data, o)[0]
u16 = lambda o: struct.unpack_from("<H", data, o)[0]

STR_OFF, F_OFF, TD_OFF = u32(24), u32(96), u32(160)
ATTR_OFF, RANGE_OFF, RANGE_SIZE = u32(200), u32(208), u32(212)
TD_SIZE = u32(164)


def cstr(o):
    return data[o:data.index(b"\0", o)].decode("utf-8", "replace")


td = next(
    (
        TD_OFF + i * 88
        for i in range(TD_SIZE // 88)
        if cstr(STR_OFF + u32(TD_OFF + i * 88)) == "CSLikeProfileReq"
    ),
    None,
)
assert td, "CSLikeProfileReq no encontrado"
fstart, fcount = u32(td + 36), u16(td + 72)
print(f"typedef@{td:#x} fields={fcount}")

for j in range(fcount):
    fb = F_OFF + (fstart + j) * 12
    name, token = cstr(STR_OFF + u32(fb)), u32(fb + 8)
    print(f"  campo {name!r} token={token:#x}")
    for r in range(RANGE_SIZE // 8):
        rb = RANGE_OFF + r * 8
        if u32(rb) != token:
            continue
        blob = data[ATTR_OFF + u32(rb + 4):]
        pos = [0]

        def cu():
            v = s = 0
            while True:
                b = blob[pos[0]]
                pos[0] += 1
                v |= (b & 0x7F) << s
                s += 7
                if not b & 0x80:
                    return v

        while True:
            n = cu()
            if n == 0:
                break
            ctor = cu()
            args = []
            for _ in range(n):
                t = cu()
                if t == 0x08:
                    args.append(("int", cu()))
                elif t == 0x0E:
                    ln = cu()
                    args.append(("str", blob[pos[0]:pos[0] + ln]))
                    pos[0] += ln
                else:
                    args.append(("t", t))
            print(f"    ctor={ctor} args={args}")
