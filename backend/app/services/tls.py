"""A certificate authority of the laptop's own, and an https door for the phone scanner.

Why this exists: iOS Safari only hands the camera to a *secure* page. Over plain http on the
shop's Wi-Fi the phone page cannot open a live camera at all, no matter what the page does. So
the laptop makes its own root certificate, keeps the key next to its database, and serves the
same page over https on 3443 with a certificate that names its own network address. The phone
trusts that root once, and from then on the live camera works.

Nothing here touches the internet and nothing is signed by anybody else: this is a private
authority for one machine, used only on the local network.

Pure Python on purpose. The shipped runtime has no cryptography package and no openssl binary,
so the RSA keys and the X.509 certificates are built here, byte by byte, with hashlib for the
signature digest.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import os
import secrets
import socket
import ssl
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

# --------------------------------------------------------------------------- DER encoding


def _length(n: int) -> bytes:
    if n < 0x80:
        return bytes([n])
    raw = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(raw)]) + raw


def _tlv(tag: int, body: bytes) -> bytes:
    return bytes([tag]) + _length(len(body)) + body


def _int(v: int) -> bytes:
    if v == 0:
        return _tlv(0x02, b"\x00")
    raw = v.to_bytes((v.bit_length() + 8) // 8, "big")
    return _tlv(0x02, raw)


def _seq(*items: bytes) -> bytes:
    return _tlv(0x30, b"".join(items))


def _set(*items: bytes) -> bytes:
    return _tlv(0x31, b"".join(items))


def _oid(dotted: str) -> bytes:
    parts = [int(p) for p in dotted.split(".")]
    body = bytearray([parts[0] * 40 + parts[1]])
    for p in parts[2:]:
        chunk = [p & 0x7F]
        p >>= 7
        while p:
            chunk.append(0x80 | (p & 0x7F))
            p >>= 7
        body.extend(reversed(chunk))
    return _tlv(0x06, bytes(body))


def _null() -> bytes:
    return b"\x05\x00"


def _bitstring(data: bytes, unused: int = 0) -> bytes:
    return _tlv(0x03, bytes([unused]) + data)


def _octets(data: bytes) -> bytes:
    return _tlv(0x04, data)


def _utf8(text: str) -> bytes:
    return _tlv(0x0C, text.encode("utf-8"))


def _printable(text: str) -> bytes:
    return _tlv(0x13, text.encode("ascii", "replace"))


def _utctime(when: _dt.datetime) -> bytes:
    return _tlv(0x17, when.strftime("%y%m%d%H%M%SZ").encode("ascii"))


def _gentime(when: _dt.datetime) -> bytes:
    return _tlv(0x18, when.strftime("%Y%m%d%H%M%SZ").encode("ascii"))


def _time(when: _dt.datetime) -> bytes:
    return _utctime(when) if when.year < 2050 else _gentime(when)


# --------------------------------------------------------------------------- RSA keys

_OID_RSA = "1.2.840.113549.1.1.1"
_OID_SHA256_RSA = "1.2.840.113549.1.1.11"
_OID_CN = "2.5.4.3"
_OID_O = "2.5.4.10"
_OID_C = "2.5.4.6"
_OID_BASIC = "2.5.29.19"
_OID_KEYUSE = "2.5.29.15"
_OID_SAN = "2.5.29.17"
_OID_EKU = "2.5.29.37"
_OID_SERVER_AUTH = "1.3.6.1.5.5.7.3.1"
_OID_SKI = "2.5.29.14"
_OID_AKI = "2.5.29.35"

_SMALL_PRIMES = [p for p in range(3, 2000, 2) if all(p % d for d in range(3, int(p ** 0.5) + 1, 2))]


def _is_prime(n: int, rounds: int = 24) -> bool:
    if n < 2:
        return False
    for p in (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37):
        if n % p == 0:
            return n == p
    d, s = n - 1, 0
    while d % 2 == 0:
        d //= 2
        s += 1
    rng = secrets.SystemRandom()
    for _ in range(rounds):
        a = rng.randrange(2, n - 2)
        x = pow(a, d, n)
        if x in (1, n - 1):
            continue
        for _ in range(s - 1):
            x = pow(x, 2, n)
            if x == n - 1:
                break
        else:
            return False
    return True


def _prime(bits: int) -> int:
    rng = secrets.SystemRandom()
    while True:
        cand = rng.getrandbits(bits) | (1 << (bits - 1)) | (1 << (bits - 2)) | 1
        if any(cand % p == 0 for p in _SMALL_PRIMES):
            continue
        if _is_prime(cand):
            return cand


def generate_key(bits: int = 2048) -> dict:
    """A fresh RSA key. Pure Python, so a couple of seconds; it happens once, ever."""
    e = 65537
    while True:
        p = _prime(bits // 2)
        q = _prime(bits // 2)
        if p == q:
            continue
        n = p * q
        if n.bit_length() != bits:
            continue
        phi = (p - 1) * (q - 1)
        if phi % e == 0:
            continue
        d = pow(e, -1, phi)
        return {"n": n, "e": e, "d": d, "p": p, "q": q,
                "dp": d % (p - 1), "dq": d % (q - 1), "qinv": pow(q, -1, p), "bits": bits}


def _pkcs1(key: dict) -> bytes:
    """RSAPrivateKey, the plain 'RSA PRIVATE KEY' PEM body every TLS stack accepts."""
    return _seq(_int(0), _int(key["n"]), _int(key["e"]), _int(key["d"]), _int(key["p"]),
                _int(key["q"]), _int(key["dp"]), _int(key["dq"]), _int(key["qinv"]))


def _pem(label: str, der: bytes) -> bytes:
    import base64
    b64 = base64.encodebytes(der).replace(b"\n", b"")
    lines = [b64[i:i + 64] for i in range(0, len(b64), 64)]
    return (b"-----BEGIN " + label.encode() + b"-----\n" + b"\n".join(lines) +
            b"\n-----END " + label.encode() + b"-----\n")


_DIGEST_INFO_SHA256 = bytes.fromhex("3031300d060960864801650304020105000420")


def _sign(key: dict, message: bytes) -> bytes:
    """RSASSA-PKCS1-v1_5 with SHA-256: the DigestInfo block, padded, then one modexp."""
    digest = hashlib.sha256(message).digest()
    block = _DIGEST_INFO_SHA256 + digest
    size = (key["n"].bit_length() + 7) // 8
    if len(block) + 11 > size:
        raise ValueError("key too small for SHA-256 signature")
    padded = b"\x00\x01" + b"\xff" * (size - len(block) - 3) + b"\x00" + block
    return pow(int.from_bytes(padded, "big"), key["d"], key["n"]).to_bytes(size, "big")


# --------------------------------------------------------------------------- X.509


def _spki(key: dict) -> bytes:
    pub = _seq(_int(key["n"]), _int(key["e"]))
    return _seq(_seq(_oid(_OID_RSA), _null()), _bitstring(pub))


def _name(common_name: str, org: str = "Mahal") -> bytes:
    return _seq(_set(_seq(_oid(_OID_C), _printable("EG"))),
                _set(_seq(_oid(_OID_O), _utf8(org))),
                _set(_seq(_oid(_OID_CN), _utf8(common_name))))


def _ski(key: dict) -> bytes:
    """Subject key identifier: SHA-1 of the public key bits, the usual cheap derivation."""
    pub = _seq(_int(key["n"]), _int(key["e"]))
    return hashlib.sha1(pub).digest()


def _extensions(items: list[tuple[str, bytes, bool]]) -> bytes:
    out = b""
    for oid, value, critical in items:
        out += _seq(_oid(oid), b"\x01\x01\xff" if critical else b"", _octets(value))
    return _tlv(0xA3, _seq(out))  # [3] EXPLICIT Extensions


def _certificate(subject: str, key: dict, issuer: str, issuer_key: dict, days: int,
                 extensions: list[tuple[str, bytes, bool]], serial: int | None = None) -> bytes:
    now = _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0)
    # Backdated an hour: a laptop clock a few minutes off must not make the phone reject it.
    start = now - _dt.timedelta(hours=1)
    end = now + _dt.timedelta(days=days)
    tbs = _seq(
        _tlv(0xA0, _int(2)),                       # version 3
        _int(serial if serial is not None else secrets.randbits(63) | 1),
        _seq(_oid(_OID_SHA256_RSA), _null()),
        _name(issuer),
        _seq(_time(start), _time(end)),
        _name(subject),
        _spki(key),
        _extensions(extensions),
    )
    sig = _sign(issuer_key, tbs)
    return _seq(tbs, _seq(_oid(_OID_SHA256_RSA), _null()), _bitstring(sig))


def _san(names: list[str], ips: list[str]) -> bytes:
    items = b""
    for n in names:
        items += _tlv(0x82, n.encode("idna"))          # dNSName
    for ip in ips:
        items += _tlv(0x87, socket.inet_aton(ip))      # iPAddress
    return _seq(items)


def make_ca() -> dict:
    key = generate_key(2048)
    exts = [
        (_OID_BASIC, _seq(b"\x01\x01\xff", _int(0)), True),
        (_OID_KEYUSE, _bitstring(bytes([0x86]), 1), True),   # keyCertSign + cRLSign
        (_OID_SKI, _octets(_ski(key)), False),
    ]
    return {"key": key, "der": _certificate("Mahal Local CA", key, "Mahal Local CA", key, 3650, exts)}


def make_server(ca: dict, ips: list[str], names: list[str]) -> tuple[dict, bytes]:
    key = generate_key(2048)
    exts = [
        (_OID_BASIC, _seq(b"\x01\x01\x00"), True),           # not a CA
        (_OID_KEYUSE, _bitstring(bytes([0xA0]), 5), True),   # digitalSignature + keyEncipherment
        (_OID_EKU, _seq(_oid(_OID_SERVER_AUTH)), False),
        (_OID_SAN, _san(names, ips), False),
        (_OID_SKI, _octets(_ski(key)), False),
        (_OID_AKI, _seq(_tlv(0x80, _ski(ca["key"]))), False),
    ]
    der = _certificate("Mahal", key, "Mahal Local CA", ca["key"], 800, exts)
    return {"key": key, "der": der}, der


# --------------------------------------------------------------------------- files on disk


# --------------------------------------------------------------------------- standard tooling
# The certificates below are built with `cryptography`, the audited library every Python TLS stack
# uses, when it is available. The pure-Python builder above stays as a fallback for a machine that
# does not have it yet, but it is not the preferred path.
#
# The root is name-constrained: it may only vouch for the private network ranges and for .local
# names, so a trusted root on the phone cannot be used to impersonate a public site. That keeps a
# stolen key from turning the phone's trust into a general interception tool.

_PRIVATE_NETS = ("127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16")


def have_standard_tls() -> bool:
    try:
        import cryptography  # noqa: F401
        return True
    except Exception:
        return False


def _make_standard(ips: list[str], names: list[str]) -> dict:
    """Root + server certificate with `cryptography`. Returns DER bytes for both and PEM keys."""
    import datetime as dt
    import ipaddress
    from cryptography import x509
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    now = dt.datetime.now(dt.timezone.utc)
    ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    ca_name = x509.Name([x509.NameAttribute(NameOID.COUNTRY_NAME, "EG"),
                         x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Mahal"),
                         x509.NameAttribute(NameOID.COMMON_NAME, "Mahal Local CA")])
    permitted = [x509.IPAddress(ipaddress.ip_network(n)) for n in _PRIVATE_NETS]
    # The root may only vouch for this machine's own names: "local" covers *.local, "localhost" is
    # named separately because it is not under it, and the machine's own host name has to be listed
    # too — a strict validator (OpenSSL, and iOS is one) rejects a leaf name outside the permitted
    # subtree with "permitted subtree violation", which reads to the customer as a broken page.
    seen = set()
    for n in ["local", "localhost"] + [x for x in names if x]:
        low = n.strip().lower()
        if low and low not in seen:
            seen.add(low)
            permitted.append(x509.DNSName(low))
    ca = (x509.CertificateBuilder().subject_name(ca_name).issuer_name(ca_name)
          .public_key(ca_key.public_key()).serial_number(x509.random_serial_number())
          .not_valid_before(now - dt.timedelta(hours=1))
          .not_valid_after(now + dt.timedelta(days=3650))
          .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
          .add_extension(x509.KeyUsage(digital_signature=False, content_commitment=False,
                                       key_encipherment=False, data_encipherment=False, key_agreement=False,
                                       key_cert_sign=True, crl_sign=True, encipher_only=False,
                                       decipher_only=False), critical=True)
          .add_extension(x509.NameConstraints(permitted_subtrees=permitted, excluded_subtrees=None),
                         critical=True)
          .add_extension(x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()), critical=False)
          .sign(ca_key, hashes.SHA256()))

    leaf_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    sans = [x509.IPAddress(ipaddress.ip_address(ip)) for ip in ips]
    for n in names:
        sans.append(x509.DNSName(n))
    leaf = (x509.CertificateBuilder()
            .subject_name(x509.Name([x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Mahal"),
                                     x509.NameAttribute(NameOID.COMMON_NAME, "Mahal")]))
            .issuer_name(ca_name).public_key(leaf_key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - dt.timedelta(hours=1))
            .not_valid_after(now + dt.timedelta(days=800))     # under the 825-day iOS ceiling
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.KeyUsage(digital_signature=True, content_commitment=False,
                                         key_encipherment=True, data_encipherment=False, key_agreement=False,
                                         key_cert_sign=False, crl_sign=False, encipher_only=False,
                                         decipher_only=False), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .add_extension(x509.SubjectAlternativeName(sans), critical=False)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(leaf_key.public_key()), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()),
                           critical=False)
            .sign(ca_key, hashes.SHA256()))

    return {
        "ca_der": ca.public_bytes(serialization.Encoding.DER),
        "ca_pem": ca.public_bytes(serialization.Encoding.PEM),
        "ca_key_pem": ca_key.private_bytes(serialization.Encoding.PEM,
                                           serialization.PrivateFormat.TraditionalOpenSSL,
                                           serialization.NoEncryption()),
        "srv_pem": leaf.public_bytes(serialization.Encoding.PEM),
        "srv_key_pem": leaf_key.private_bytes(serialization.Encoding.PEM,
                                              serialization.PrivateFormat.TraditionalOpenSSL,
                                              serialization.NoEncryption()),
    }


def _base_dir() -> str:
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, "mam-erp-desktop", "tls")


def paths() -> dict:
    d = _base_dir()
    return {"dir": d, "ca_crt": os.path.join(d, "mahal-ca.crt"),
            "ca_key": os.path.join(d, "mahal-ca.key"),
            "srv_crt": os.path.join(d, "mahal-server.crt"), "srv_key": os.path.join(d, "mahal-server.key"),
            "meta": os.path.join(d, "sans.json")}


def _read(path: str) -> bytes | None:
    try:
        with open(path, "rb") as f:
            return f.read()
    except Exception:
        return None


def ensure(ips: list[str], names: list[str]) -> dict:
    """Make the root and the server certificate if they are missing, or if the laptop's address
    changed since they were made (a new Wi-Fi means a new number, and a certificate that names
    the old one is useless). Returns the file paths plus what was made now."""
    import json
    p = paths()
    os.makedirs(p["dir"], exist_ok=True)
    want = {"ips": sorted(set(ips)), "names": sorted(set(names))}
    made = {"ca": False, "server": False}

    # Prefer the standard TLS library, but only on a machine that has no root yet. An existing root
    # is never replaced: the phone has already been told to trust it, and swapping it would put the
    # "not private" warning back in front of the customer for nothing.
    gen_file = os.path.join(p["dir"], "generator.txt")
    try:
        with open(gen_file, encoding="utf-8") as f:
            generator = f.read().strip()
    except Exception:
        generator = ""
    have_root = bool(_read(p["ca_crt"])) and bool(_read(p["ca_key"]))
    if have_standard_tls() and generator != "standard" and not have_root:
        m = _make_standard(want["ips"], want["names"])
        with open(p["ca_crt"], "wb") as f:
            f.write(m["ca_pem"])
        with open(p["ca_key"], "wb") as f:
            f.write(m["ca_key_pem"])
        harden_key(p["ca_key"])
        with open(p["srv_crt"], "wb") as f:
            f.write(m["srv_pem"] + m["ca_pem"])
        with open(p["srv_key"], "wb") as f:
            f.write(m["srv_key_pem"])
        harden_key(p["srv_key"])
        with open(p["meta"], "w", encoding="utf-8") as f:
            json.dump(want, f)
        with open(gen_file, "w", encoding="utf-8") as f:
            f.write("standard")
        return {**p, "ca": True, "server": True, "ca_der": m["ca_der"], "ca_bytes": m["ca_pem"],
                "generator": "standard"}

    ca_pem = _read(p["ca_crt"])
    ca_key_pem = _read(p["ca_key"])
    if not ca_pem or not ca_key_pem:
        ca = make_ca()
        ca_pem = _pem("CERTIFICATE", ca["der"])
        with open(p["ca_crt"], "wb") as f:
            f.write(ca_pem)
        with open(p["ca_key"], "wb") as f:
            f.write(_pem("RSA PRIVATE KEY", _pkcs1(ca["key"])))
        harden_key(p["ca_key"])
        ca_der, ca_key_pem = ca["der"], _read(p["ca_key"])
        made["ca"] = True
        meta: dict = {}
    else:
        ca_der = _pem_to_der(ca_pem)
        try:
            with open(p["meta"], encoding="utf-8") as f:
                meta = json.load(f)
        except Exception:
            meta = {}

    if (not made["ca"] and meta.get("ips") == want["ips"] and meta.get("names") == want["names"]
            and _read(p["srv_crt"]) and _read(p["srv_key"])):
        return {**p, **made, "ca_der": ca_der, "ca_bytes": ca_pem}

    ca_key = _key_from_pem(ca_key_pem)
    srv, srv_der = make_server({"key": ca_key, "der": ca_der}, want["ips"], want["names"])
    with open(p["srv_crt"], "wb") as f:
        f.write(_pem("CERTIFICATE", srv_der) + _pem("CERTIFICATE", ca_der))
    with open(p["srv_key"], "wb") as f:
        f.write(_pem("RSA PRIVATE KEY", _pkcs1(srv["key"])))
    harden_key(p["srv_key"])
    with open(p["meta"], "w", encoding="utf-8") as f:
        json.dump(want, f)
    made["server"] = True
    return {**p, **made, "ca_der": ca_der, "ca_bytes": ca_pem}


def _pem_to_der(pem: bytes) -> bytes:
    import base64
    body = b"".join(line for line in pem.splitlines() if line and not line.startswith(b"-----"))
    return base64.b64decode(body)


def _key_from_pem(pem: bytes) -> dict:
    """Re-sign with the stored root key after a restart: the PEM holds every number, so read
    them back instead of keeping the key in memory."""
    ints = _der_ints(_pem_to_der(pem))
    # RSAPrivateKey starts with a version integer, then the nine numbers we need.
    n, e, d, p_, q, dp, dq, qinv = ints[1:9]
    return {"n": n, "e": e, "d": d, "p": p_, "q": q, "dp": dp, "dq": dq, "qinv": qinv}


def _der_ints(der: bytes) -> list[int]:
    """Read the INTEGERs out of an RSAPrivateKey SEQUENCE, in order."""
    out: list[int] = []

    def walk(buf: bytes) -> None:
        i = 0
        while i < len(buf):
            tag = buf[i]
            i += 1
            first = buf[i]
            i += 1
            if first & 0x80:
                cnt = first & 0x7F
                ln = int.from_bytes(buf[i:i + cnt], "big")
                i += cnt
            else:
                ln = first
            body = buf[i:i + ln]
            i += ln
            if tag == 0x02:
                out.append(int.from_bytes(body, "big"))
            elif tag == 0x30:
                walk(body)

    walk(der)
    return out


# --------------------------------------------------------------------------- the https door


class _Proxy(BaseHTTPRequestHandler):
    """One https page, forwarded to the web server already running on loopback.

    Nothing is stored and nothing is decided here: the phone gets exactly the page the desktop
    serves, only over a connection iOS will let open a camera on.
    """
    protocol_version = "HTTP/1.1"
    server_version = "Mahal"

    def log_message(self, *_args) -> None:  # keep the console quiet
        return

    def _forward(self) -> None:
        """Hand the request to the function this server was started with. No upstream, no proxy:
        the answer is produced in this process, so nothing here depends on another server's port."""
        length = int(self.headers.get("content-length") or 0)
        body = self.rfile.read(length) if length else b""
        parsed = urlparse(self.path or "/")
        query = parse_qs(parsed.query)
        try:
            status, ctype, payload = self.server.serve(self.command, parsed.path, query, body,
                                                       self.client_address[0] if self.client_address else "")
        except Exception as e:  # never leak a traceback to the phone
            status, ctype, payload = 500, "text/plain; charset=utf-8", ("Mahal: %s" % e).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(payload)

    do_GET = _forward
    do_POST = _forward
    do_PUT = _forward
    do_DELETE = _forward
    do_HEAD = _forward
    do_PATCH = _forward


_STATE: dict = {"server": None, "port": 0, "error": "", "ready": False, "started": 0.0}
_STATE_LOCK = threading.Lock()


def status() -> dict:
    return {"ready": bool(_STATE.get("ready")), "port": int(_STATE.get("port") or 0),
            "error": str(_STATE.get("error") or "")}


def stop() -> None:
    srv = _STATE.get("server")
    if srv is not None:
        try:
            srv.shutdown()
        except Exception:
            pass
        try:
            srv.server_close()
        except Exception:
            pass
    _STATE.update({"server": None, "ready": False, "port": 0})


def harden_key(path: str) -> None:
    """A private key belongs to the account that made it. On Windows the file inherits whatever the
    folder allows, so the inherited rights are removed and only the owner keeps access; elsewhere
    the file is simply 0600."""
    try:
        if os.name == "nt":
            import subprocess
            user = os.environ.get("USERNAME", "")
            subprocess.run(["icacls", path, "/inheritance:r",
                            "/grant:r", (user + ":F") if user else "Administrators:F"],
                           capture_output=True, text=True, timeout=20)
        else:
            os.chmod(path, 0o600)
    except Exception:
        pass


def start(listen_port: int, serve, ca_bytes: bytes, cert_file: str, key_file: str,
          tries: int = 6) -> dict:
    """Serve https on the first free port from listen_port up. `serve(method, path, query, body)`
    answers every request; this module owns the certificate and the socket, nothing else.
    Safe to call twice."""
    with _STATE_LOCK:
        if _STATE.get("ready"):
            return status()
        last = ""
        for off in range(tries):
            port = listen_port + off
            try:
                srv = ThreadingHTTPServer(("0.0.0.0", port), _Proxy)
            except Exception as e:  # port taken: try the next one
                last = str(e)
                continue
            srv.daemon_threads = True
            srv.serve = serve
            srv.ca_bytes = ca_bytes
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.minimum_version = ssl.TLSVersion.TLSv1_2
            ctx.load_cert_chain(certfile=cert_file, keyfile=key_file)
            srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
            t = threading.Thread(target=srv.serve_forever, name="mahal-https", daemon=True)
            t.start()
            _STATE.update({"server": srv, "port": port, "ready": True, "error": "",
                           "started": time.time()})
            return status()
        _STATE.update({"ready": False, "error": last or "no free port"})
        return status()
