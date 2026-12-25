"""Open messages locked to a future drand round (BLS12-381, quicknet), in plain Python.

A sender locks a message to a round number. The drand network publishes one signature per
round, every three seconds, and that signature is the key. Nobody can open it earlier, and
anybody can open it afterwards. Format: github.com/ideal-lab5/timelock (Boneh-Franklin
identity encryption around AES-256-GCM).
"""
from __future__ import annotations

import hashlib
import struct

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

GENESIS, PERIOD = 1692803367, 3  # quicknet
P = 0x1A0111EA397FE69A4B1BA7B6434BACD764774B84F38512BF6730D2A0F6B0F6241EABFFFEB153FFFFB9FEFFFFFFFFAAAB
X = 0xD201000000010000  # the curve parameter is -X
ONE2, ZERO2 = (1, 0), (0, 0)
ZERO6, ONE6 = (ZERO2,) * 3, (ONE2, ZERO2, ZERO2)
ONE12 = (ONE6, ZERO6)


def round_at(seconds: float) -> int:
    return int((seconds - GENESIS) // PERIOD) + 1


def opens_at(number: int) -> int:
    return GENESIS + (number - 1) * PERIOD


def add2(a, b): return (a[0] + b[0]) % P, (a[1] + b[1]) % P
def sub2(a, b): return (a[0] - b[0]) % P, (a[1] - b[1]) % P
def neg2(a): return -a[0] % P, -a[1] % P
def scale2(a, k): return a[0] * k % P, a[1] * k % P
def turn2(a): return (a[0] - a[1]) % P, (a[0] + a[1]) % P  # times 1 + i


def mul2(a, b):
    x, y = a[0] * b[0], a[1] * b[1]
    return (x - y) % P, ((a[0] + a[1]) * (b[0] + b[1]) - x - y) % P


def inv2(a):
    k = pow(a[0] * a[0] + a[1] * a[1], -1, P)
    return a[0] * k % P, -a[1] * k % P


def pow2(a, n):
    out = ONE2
    for bit in bin(n)[2:]:
        out = mul2(out, out)
        if bit == "1":
            out = mul2(out, a)
    return out


def add6(a, b): return tuple(map(add2, a, b))
def sub6(a, b): return tuple(map(sub2, a, b))
def neg6(a): return tuple(map(neg2, a))
def turn6(a): return turn2(a[2]), a[0], a[1]


def mul6(a, b):
    x, y, z = mul2(a[0], b[0]), mul2(a[1], b[1]), mul2(a[2], b[2])
    p = sub2(sub2(mul2(add2(a[1], a[2]), add2(b[1], b[2])), y), z)
    q = sub2(sub2(mul2(add2(a[0], a[1]), add2(b[0], b[1])), x), y)
    r = sub2(sub2(mul2(add2(a[0], a[2]), add2(b[0], b[2])), x), z)
    return add2(x, turn2(p)), add2(q, turn2(z)), add2(r, y)


def inv6(a):
    x = sub2(mul2(a[0], a[0]), turn2(mul2(a[1], a[2])))
    y = sub2(turn2(mul2(a[2], a[2])), mul2(a[0], a[1]))
    z = sub2(mul2(a[1], a[1]), mul2(a[0], a[2]))
    k = inv2(add2(mul2(a[0], x), turn2(add2(mul2(a[2], y), mul2(a[1], z)))))
    return mul2(x, k), mul2(y, k), mul2(z, k)


def mul12(a, b):
    x, y = mul6(a[0], b[0]), mul6(a[1], b[1])
    return add6(x, turn6(y)), sub6(sub6(mul6(add6(a[0], a[1]), add6(b[0], b[1])), x), y)


def conj12(a): return a[0], neg6(a[1])


def inv12(a):
    k = inv6(sub6(mul6(a[0], a[0]), turn6(mul6(a[1], a[1]))))
    return mul6(a[0], k), neg6(mul6(a[1], k))


TWIST = [pow2((1, 1), k * (P - 1) // 6) for k in range(6)]


def frob12(a):
    flip = lambda v, k: mul2((v[0], -v[1] % P), TWIST[k])
    return (tuple(flip(a[0][i], 2 * i) for i in range(3)), tuple(flip(a[1][i], 2 * i + 1) for i in range(3)))


def power_x(a):
    """a ** -X for a in the cyclotomic subgroup, where the inverse is the conjugate."""
    out = a
    for bit in bin(X)[3:]:
        out = mul12(out, out)
        if bit == "1":
            out = mul12(out, a)
    return conj12(out)


def pairing(p, q):
    """The optimal ate pairing of p in G1 and q in G2, cubed as every common library does."""
    (px, py), (tx, ty), f = p, q, ONE12
    for bit in bin(X)[3:]:
        for step in ("double", "add")[: 1 + (bit == "1")]:
            if step == "double":
                f = mul12(f, f)
                slope = mul2(scale2(mul2(tx, tx), 3), inv2(scale2(ty, 2)))
                ox = tx
            else:
                slope = mul2(sub2(ty, q[1]), inv2(sub2(tx, q[0])))
                ox = q[0]
            line = ((sub2(mul2(slope, tx), ty), scale2(neg2(slope), px), ZERO2), (ZERO2, (py, 0), ZERO2))
            nx = sub2(sub2(mul2(slope, slope), tx), ox)
            tx, ty = nx, sub2(mul2(slope, sub2(tx, nx)), ty)
            f = mul12(f, line)
    f = conj12(f)
    f = mul12(conj12(f), inv12(f))
    f = mul12(frob12(frob12(f)), f)
    a = mul12(power_x(f), conj12(f))
    a = mul12(power_x(a), conj12(a))
    b = mul12(power_x(a), frob12(a))
    c = mul12(mul12(power_x(power_x(b)), frob12(frob12(b))), conj12(b))
    return mul12(c, mul12(f, mul12(f, f)))


def _larger(y): return y > (P - 1) // 2


def g1(data: bytes):
    if len(data) != 48 or not data[0] & 0x80 or data[0] & 0x40:
        raise ValueError("not a compressed G1 point")
    x = int.from_bytes(bytes([data[0] & 0x1F]) + data[1:], "big")
    y = pow(x ** 3 + 4, (P + 1) // 4, P)
    if x >= P or (y * y - x ** 3 - 4) % P:
        raise ValueError("not on the curve")
    return x, (y if _larger(y) == bool(data[0] & 0x20) else P - y)


def root2(a):
    if a[1] == 0 and pow(a[0], (P - 1) // 2, P) in (0, 1):
        return pow(a[0], (P + 1) // 4, P), 0
    u = pow2(a, (P - 3) // 4)
    x, v = mul2(u, a), mul2(mul2(u, u), a)
    y = (-x[1] % P, x[0]) if v == (P - 1, 0) else mul2(pow2(add2(ONE2, v), (P - 1) // 2), x)
    if mul2(y, y) != a:
        raise ValueError("not on the curve")
    return y


def g2(data: bytes):
    if len(data) != 96 or not data[0] & 0x80 or data[0] & 0x40:
        raise ValueError("not a compressed G2 point")
    x = int.from_bytes(data[48:], "big"), int.from_bytes(bytes([data[0] & 0x1F]) + data[1:48], "big")
    if max(x) >= P:
        raise ValueError("not in the field")
    y = root2(add2(mul2(x, mul2(x, x)), (4, 4)))
    return x, (y if _larger(y[1] or y[0]) == bool(data[0] & 0x20) else neg2(y))


def _vec(data: bytes) -> tuple[bytes, bytes]:
    n = struct.unpack_from("<Q", data)[0]
    if n > len(data) - 8:
        raise ValueError("length runs past the end")
    return data[8:8 + n], data[8 + n:]


def _xor(a: bytes, b: bytes) -> bytes: return bytes(x ^ y for x, y in zip(a, b))


def unlock(locked: bytes, signature: bytes) -> bytes:
    """The message inside, given the drand signature of the round it was locked to."""
    u, rest = locked[:96], locked[96:]
    if len(rest) >= 80 and rest[:8] == rest[40:48] == struct.pack("<Q", 32):
        rest = rest[8:40] + rest[48:]
    v, w, rest = rest[:32], rest[32:64], rest[64:]
    pair = pairing(g1(signature), g2(u))
    raw = b"".join(c.to_bytes(48, "little") for six in pair for two in six for c in two)
    sigma = _xor(v, hashlib.sha256(raw).digest())
    key = _xor(w, hashlib.sha256(sigma).digest())
    body, _ = _vec(rest)
    text, tail = _vec(body)
    return AESGCM(key).decrypt(_vec(tail)[0], text, b"")
