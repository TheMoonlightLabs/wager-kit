"""Pure-Python RFC 8032 Ed25519 signing & verification (zero external dependencies)."""

import hashlib

P = 2**255 - 19
L = 2**252 + 27742317777372353535851937790883648493
D = (-121665 * pow(121666, P - 2, P)) % P
I = pow(2, (P - 1) // 4, P)


def _sha512(data: bytes) -> bytes:
    return hashlib.sha512(data).digest()


def _xrecover(y: int) -> int:
    xx = (y * y - 1) * pow(D * y * y + 1, P - 2, P) % P
    x = pow(xx, (P + 3) // 8, P)
    if (x * x - xx) % P != 0:
        x = (x * I) % P
    if x % 2 != 0:
        x = P - x
    return x


_BY = (4 * pow(5, P - 2, P)) % P
_BX = _xrecover(_BY)
B = (_BX % P, _BY % P, 1, (_BX * _BY) % P)


def _point_add(p1, p2):
    x1, y1, z1, t1 = p1
    x2, y2, z2, t2 = p2
    a = ((y1 - x1) * (y2 - x2)) % P
    b = ((y1 + x1) * (y2 + x2)) % P
    c = (2 * t1 * t2 * D) % P
    d = (2 * z1 * z2) % P
    e = (b - a) % P
    f = (d - c) % P
    g = (d + c) % P
    h = (b + a) % P
    return ((e * f) % P, (g * h) % P, (f * g) % P, (e * h) % P)


def _scalar_mult(pt, s: int):
    res = (0, 1, 1, 0)
    addend = pt
    while s > 0:
        if s & 1:
            res = _point_add(res, addend)
        addend = _point_add(addend, addend)
        s >>= 1
    return res


def _encode_point(pt) -> bytes:
    x, y, z, _ = pt
    zi = pow(z, P - 2, P)
    x = (x * zi) % P
    y = (y * zi) % P
    b = bytearray(y.to_bytes(32, "little"))
    b[31] |= (x & 1) << 7
    return bytes(b)


def _decode_point(enc: bytes):
    if len(enc) != 32:
        raise ValueError("Encoded point must be 32 bytes")
    y = int.from_bytes(enc, "little") & ((1 << 255) - 1)
    sign = (enc[31] >> 7) & 1
    if y >= P:
        raise ValueError("Invalid y coordinate")
    x = _xrecover(y)
    if (x & 1) != sign:
        x = P - x
    pt = (x, y, 1, (x * y) % P)
    if (-x * x + y * y - 1 - D * x * x * y * y) % P != 0:
        raise ValueError("Point not on curve")
    return pt


def _expand_seed(seed: bytes):
    if len(seed) != 32:
        raise ValueError("Ed25519 seed must be 32 bytes")
    h = bytearray(_sha512(seed))
    h[0] &= 248
    h[31] &= 127
    h[31] |= 64
    a = int.from_bytes(h[:32], "little")
    prefix = bytes(h[32:])
    return a, prefix


def pubkey_from_seed(seed_hex: str) -> str:
    seed = bytes.fromhex(seed_hex.strip())
    a, _ = _expand_seed(seed)
    return _encode_point(_scalar_mult(B, a)).hex()


def sign_message(seed_hex: str, message: bytes | str) -> str:
    if isinstance(message, str):
        message = message.encode("utf-8")
    seed = bytes.fromhex(seed_hex.strip())
    a, prefix = _expand_seed(seed)
    pub = _encode_point(_scalar_mult(B, a))
    r = int.from_bytes(_sha512(prefix + message), "little") % L
    r_enc = _encode_point(_scalar_mult(B, r))
    k = int.from_bytes(_sha512(r_enc + pub + message), "little") % L
    s = (r + k * a) % L
    return (r_enc + s.to_bytes(32, "little")).hex()


def verify_signature(pubkey_hex: str, message: bytes | str, sig_hex: str) -> bool:
    if isinstance(message, str):
        message = message.encode("utf-8")
    try:
        pub = bytes.fromhex(pubkey_hex.strip())
        sig = bytes.fromhex(sig_hex.strip())
        if len(pub) != 32 or len(sig) != 64:
            return False
        a_pt = _decode_point(pub)
        r_enc = sig[:32]
        r_pt = _decode_point(r_enc)
        s = int.from_bytes(sig[32:], "little")
        if s >= L:
            return False
        k = int.from_bytes(_sha512(r_enc + pub + message), "little") % L
        lhs = _scalar_mult(B, s)
        rhs = _point_add(r_pt, _scalar_mult(a_pt, k))
        return _encode_point(lhs) == _encode_point(rhs)
    except Exception:
        return False
