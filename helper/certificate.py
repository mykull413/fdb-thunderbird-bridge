"""Make a private key and a certificate for 127.0.0.1, with nothing but Python's own library.

The original program insists on TLS, and Python cannot make a certificate by itself. The key is ECDSA on the curve P-256;
the formulas and constants are the published ones (FIPS 186-5, SEC 1). This code runs once, on the person's own computer,
to make one key. It is not written to resist someone timing it, so do not reuse it for a server that signs for strangers;
the signing during connections is done by Python's ssl module (OpenSSL).
"""

import base64
import hashlib
import secrets
import time

P = 0xffffffff00000001000000000000000000000000ffffffffffffffffffffffff
N = 0xffffffff00000000ffffffffffffffffbce6faada7179e84f3b9cac2fc632551
B = 0x5ac635d8aa3a93e7b3ebbd55769886bc651d06b0cc53b0f63bce3c3e27d2604b
G = (0x6b17d1f2e12c4247f8bce6e563a440f277037d812deb33a0f4a13945d898c296,
     0x4fe342e2fe1a7f9b8ee7eb4a7c0f9e162bce33576b315ececbb6406837bf51f5)

EC_KEY, P256 = '1.2.840.10045.2.1', '1.2.840.10045.3.1.7'
ECDSA_SHA256 = '1.2.840.10045.4.3.2'


def add(one, two):
    if one is None or two is None:
        return one or two
    if one[0] == two[0]:
        if (one[1] + two[1]) % P == 0:
            return None
        slope = (3 * one[0] * one[0] - 3) * pow(2 * one[1], -1, P) % P
    else:
        slope = (two[1] - one[1]) * pow(two[0] - one[0], -1, P) % P
    x = (slope * slope - one[0] - two[0]) % P
    return x, (slope * (one[0] - x) - one[1]) % P


def times(number, point):
    total = None
    while number:
        if number & 1:
            total = add(total, point)
        point = add(point, point)
        number >>= 1
    return total


def sign(secret, data):
    digest = int.from_bytes(hashlib.sha256(data).digest(), 'big')
    while True:
        once = secrets.randbelow(N - 1) + 1
        r = times(once, G)[0] % N
        s = pow(once, -1, N) * (digest + r * secret) % N
        if r and s:
            return sequence(integer(r), integer(s))


# The few pieces of DER, the certificate's binary format, that are needed here.

def tagged(tag, content):
    size = len(content)
    if size < 128:
        return bytes([tag, size]) + content
    length = size.to_bytes((size.bit_length() + 7) // 8, 'big')
    return bytes([tag, 0x80 | len(length)]) + length + content


def sequence(*parts):
    return tagged(0x30, b''.join(parts))


def integer(value):
    return tagged(0x02, value.to_bytes(value.bit_length() // 8 + 1, 'big'))


def bits(content, unused=0):
    return tagged(0x03, bytes([unused]) + content)


def octets(content):
    return tagged(0x04, content)


def identifier(dotted):
    first, second, *rest = map(int, dotted.split('.'))
    out = bytes([first * 40 + second])
    for number in rest:
        piece = [number & 127]
        while number := number >> 7:
            piece.append(number & 127 | 128)
        out += bytes(reversed(piece))
    return tagged(0x06, out)


def extension(dotted, content, critical=False):
    return sequence(identifier(dotted), tagged(0x01, b'\xff') if critical else b'', octets(content))


def moment(stamp):
    return tagged(0x17, time.strftime('%y%m%d%H%M%SZ', time.gmtime(stamp)).encode())


def pem(label, content):
    text = base64.b64encode(content).decode()
    return '-----BEGIN %s-----\n%s\n-----END %s-----\n' % (label, '\n'.join(text[i:i + 64] for i in range(0, len(text), 64)), label)


def make(years=10):
    """A fresh (certificate, private key), both as PEM text."""
    secret = secrets.randbelow(N - 1) + 1
    x, y = times(secret, G)
    public = b'\x04' + x.to_bytes(32, 'big') + y.to_bytes(32, 'big')
    name = sequence(tagged(0x31, sequence(identifier('2.5.4.3'), tagged(0x0c, b'Thunderbird Bridge (this computer only)'))))
    key_id = hashlib.sha256(public).digest()[:20]
    algorithm = sequence(identifier(ECDSA_SHA256))
    now = time.time()
    body = sequence(
        tagged(0xa0, integer(2)), integer(secrets.randbits(120) | 1 << 119), algorithm, name,
        sequence(moment(now - 86400), moment(now + years * 365 * 86400)), name,
        sequence(sequence(identifier(EC_KEY), identifier(P256)), bits(public)),
        tagged(0xa3, sequence(
            extension('2.5.29.19', sequence(), critical=True),                               # not an authority: it vouches for nobody else
            extension('2.5.29.15', bits(b'\x80', 7), critical=True),                          # digital signatures only
            extension('2.5.29.37', sequence(identifier('1.3.6.1.5.5.7.3.1'))),                # for a server
            extension('2.5.29.17', sequence(tagged(0x87, bytes([127, 0, 0, 1])))),            # this computer only
            extension('2.5.29.14', octets(key_id)),
            extension('2.5.29.35', sequence(tagged(0x80, key_id))))))
    certificate = sequence(body, algorithm, bits(sign(secret, body)))
    key = sequence(integer(1), octets(secret.to_bytes(32, 'big')), tagged(0xa0, identifier(P256)), tagged(0xa1, bits(public)))
    return pem('CERTIFICATE', certificate), pem('EC PRIVATE KEY', key)
