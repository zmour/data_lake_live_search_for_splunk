"""RS256 signature with the standard library only (Google service-account keys, PKCS#8 or PKCS#1 PEM).

Signing only, never encryption, so PKCS#1 v1.5 with SHA-256 is the whole job: parse the key, build the
DigestInfo block and raise it to the private exponent (with the CRT values for speed)."""
import base64
import hashlib
import re

SHA256_PREFIX = bytes.fromhex("3031300d060960864801650304020105000420")


def _der(data, i):
    """(tag, value, next_index) of the DER element at i."""
    tag = data[i]
    n = data[i + 1]
    i += 2
    if n & 0x80:
        k = n & 0x7F
        n = int.from_bytes(data[i:i + k], "big")
        i += k
    return tag, data[i:i + n], i + n


def _seq(data):
    out, i = [], 0
    while i < len(data):
        tag, val, i = _der(data, i)
        out.append((tag, val))
    return out


def load_key(pem):
    """Returns (n, e, d, p, q, dp, dq, qinv) from a PEM private key."""
    m = re.search(r"-----BEGIN (RSA )?PRIVATE KEY-----(.+?)-----END", pem, re.S)
    if not m:
        raise ValueError("No PEM private key found in the service account JSON")
    der = base64.b64decode("".join(m.group(2).split()))
    _, body, _ = _der(der, 0)
    items = _seq(body)
    if not m.group(1):  # PKCS#8: version, algorithm, OCTET STRING holding the PKCS#1 key
        octet = [v for t, v in items if t == 0x04][0]
        _, body, _ = _der(octet, 0)
        items = _seq(body)
    ints = [int.from_bytes(v, "big") for t, v in items if t == 0x02]
    if len(ints) < 9:
        raise ValueError("Unsupported private key format")
    return tuple(ints[1:9])


def sign(message, key):
    n, e, d, p, q, dp, dq, qinv = key
    k = (n.bit_length() + 7) // 8
    t = SHA256_PREFIX + hashlib.sha256(message).digest()
    em = b"\x00\x01" + b"\xff" * (k - len(t) - 3) + b"\x00" + t
    m = int.from_bytes(em, "big")
    s1, s2 = pow(m, dp, p), pow(m, dq, q)
    h = (qinv * (s1 - s2)) % p
    s = s2 + h * q
    return s.to_bytes(k, "big")


def verify(message, sig, n, e):
    """Used by the self-test only."""
    k = (n.bit_length() + 7) // 8
    em = pow(int.from_bytes(sig, "big"), e, n).to_bytes(k, "big")
    return em.endswith(SHA256_PREFIX + hashlib.sha256(message).digest())
