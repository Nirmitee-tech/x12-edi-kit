import datetime

import pytest

from x12kit.as2diag import inspect_mime, mic_is_strong

DETACHED = (b'Content-Type: multipart/signed; protocol="application/pkcs7-signature"; micalg=sha-256; boundary="b1"\r\n\r\n'
            b'--b1\r\nContent-Type: application/edi-x12\r\n\r\nISA...\r\n--b1\r\n'
            b'Content-Type: application/pkcs7-signature\r\n\r\nMIIB\r\n--b1--\r\n')
OPAQUE = b'Content-Type: application/pkcs7-mime; smime-type=signed-data; name="smime.p7m"\r\n\r\nMIIB\r\n'
UNSIGNED = b'Content-Type: application/edi-x12\r\n\r\nISA*00*...\r\n'


def test_detached_signature_is_named():
    r = inspect_mime(DETACHED)
    assert r.signed == "detached" and r.micalg == "sha-256" and r.inner_content_type == "application/edi-x12"
    assert "detached" in r.explain()


def test_opaque_signature_is_named():
    r = inspect_mime(OPAQUE)
    assert r.signed == "opaque" and "opaque" in r.explain()


def test_unsigned_payload_is_named_with_the_fix():
    r = inspect_mime(UNSIGNED)
    assert r.signed == "none" and "enable signing" in r.explain()


@pytest.mark.parametrize("alg,ok", [("sha-256", True), ("sha256", True), ("SHA-512", True), ("sha1", False), ("md5", False)])
def test_mic_strength(alg, ok):
    assert mic_is_strong(alg) is ok


# ----- full AS2 round trip with throwaway certificates ------------------------
crypto = pytest.importorskip("cryptography")
pytest.importorskip("pyas2lib")


def make_identity(name):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=30)).sign(key, hashes.SHA256()))
    key_pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL,
                                serialization.NoEncryption())
    cert_pem = cert.public_bytes(serialization.Encoding.PEM)
    return key_pem + cert_pem, cert_pem


@pytest.fixture(scope="module")
def pair():
    from x12kit.plugins.as2 import AS2Identity, AS2Partner, AS2Transport
    a_key, a_cert = make_identity("DISTRIBUTOR")
    b_key, b_cert = make_identity("SUPPLIER")
    supplier = AS2Transport(AS2Identity("SUPPLIER", b_key), {"distributor": AS2Partner("DISTRIBUTOR", "http://a", a_cert)})

    def post(url, headers, body):
        payload, mdn_body, mdn_headers = supplier.receive(headers, body)
        post.received = payload
        return 200, mdn_headers, mdn_body

    distributor = AS2Transport(AS2Identity("DISTRIBUTOR", a_key), {"supplier": AS2Partner("SUPPLIER", "http://b", b_cert)}, post=post)
    return distributor, supplier, post, (a_key, a_cert, b_key, b_cert)


def test_as2_signed_encrypted_round_trip_with_sync_mdn(pair):
    distributor, supplier, post, _ = pair
    receipt = distributor.send(b"ISA*00*test-payload~", partner="supplier", filename="po.edi")
    assert post.received == b"ISA*00*test-payload~"
    assert receipt.delivered, receipt.detail


def test_wrong_certificate_is_refused(pair):
    from x12kit import SecurityError
    from x12kit.plugins.as2 import AS2Identity, AS2Partner, AS2Transport
    _, supplier, _, (a_key, a_cert, b_key, b_cert) = pair
    stale_key, stale_cert = make_identity("DISTRIBUTOR")  # partner still trusts an old certificate
    impostor = AS2Transport(AS2Identity("DISTRIBUTOR", stale_key), {"supplier": AS2Partner("SUPPLIER", "http://b", b_cert)})
    msg = impostor.build(b"ISA*forged~", partner="supplier")
    with pytest.raises(SecurityError):
        supplier.receive(dict(msg.headers), msg.content)


def test_unsigned_inbound_is_refused_by_default(pair):
    from x12kit import SecurityError
    from x12kit.plugins.as2 import AS2Identity, AS2Partner, AS2Transport
    _, supplier, _, (a_key, a_cert, b_key, b_cert) = pair
    lazy = AS2Transport(AS2Identity("DISTRIBUTOR", a_key), {"supplier": AS2Partner("SUPPLIER", "http://b", b_cert, sign=False)})
    msg = lazy.build(b"ISA*unsigned~", partner="supplier")
    with pytest.raises(SecurityError):
        supplier.receive(dict(msg.headers), msg.content)
