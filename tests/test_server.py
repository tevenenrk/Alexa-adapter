import base64
import datetime as dt
import json

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from alexa_verifier import AlexaRequestVerifier, VerificationError, validate_cert_url

NOW = dt.datetime(2026, 12, 10, 10, 0, 0, tzinfo=dt.timezone.utc)
URL = "https://s3.amazonaws.com/echo.api/echo-api-cert.pem"


def _name(cn):
    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)])


@pytest.fixture(scope="module")
def pki():
    ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    ca = (x509.CertificateBuilder().subject_name(_name("Test Root")).issuer_name(_name("Test Root"))
          .public_key(ca_key.public_key()).serial_number(1)
          .not_valid_before(NOW - dt.timedelta(days=10)).not_valid_after(NOW + dt.timedelta(days=10))
          .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
          .add_extension(x509.KeyUsage(False, False, False, False, False, True, True, False, False),
                         critical=True)
          .add_extension(x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()), False)
          .sign(ca_key, hashes.SHA256()))
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    leaf = (x509.CertificateBuilder().subject_name(_name("echo-api.amazon.com"))
            .issuer_name(ca.subject).public_key(key.public_key()).serial_number(2)
            .not_valid_before(NOW - dt.timedelta(days=1)).not_valid_after(NOW + dt.timedelta(days=1))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName("echo-api.amazon.com")]), False)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()),
                           False)
            .sign(ca_key, hashes.SHA256()))
    return ca, key, leaf


def _verifier(pki):
    from cryptography.hazmat.primitives.serialization import Encoding

    ca, _, leaf = pki
    return AlexaRequestVerifier(roots=[ca], fetch=lambda url: leaf.public_bytes(Encoding.PEM),
                                now=lambda: NOW)


def _sign(pki, body):
    _, key, _ = pki
    sig = key.sign(body, padding.PKCS1v15(), hashes.SHA256())
    return {"SignatureCertChainUrl": URL, "Signature-256": base64.b64encode(sig).decode()}


@pytest.mark.parametrize("url", [
    "http://s3.amazonaws.com/echo.api/echo-api-cert.pem",
    "https://notamazon.com/echo.api/echo-api-cert.pem",
    "https://s3.amazonaws.com/EcHo.aPi/echo-api-cert.pem",
    "https://s3.amazonaws.com/invalid.path/echo-api-cert.pem",
    "https://s3.amazonaws.com:563/echo.api/echo-api-cert.pem",
])
def test_bad_urls(url):
    with pytest.raises(VerificationError):
        validate_cert_url(url)


def test_good_urls():
    validate_cert_url("https://S3.AMAZONAWS.COM/echo.api/echo-api-cert.pem")
    validate_cert_url("https://s3.amazonaws.com:443/echo.api/../echo.api/echo-api-cert.pem")


def test_signature_ok_and_tampered(pki):
    v = _verifier(pki)
    body = b'{"x": 1}'
    v.verify(_sign(pki, body), body, "2026-12-10T10:00:30Z")
    with pytest.raises(VerificationError):
        v.verify(_sign(pki, body), b'{"x": 2}', "2026-12-10T10:00:30Z")
    with pytest.raises(VerificationError):
        v.verify(_sign(pki, body), body, "2026-12-10T09:50:00Z")
    with pytest.raises(VerificationError):
        v.verify({}, body, "2026-12-10T10:00:30Z")


def test_untrusted_chain(pki):
    from cryptography.hazmat.primitives.serialization import Encoding

    _, _, leaf = pki
    k = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    other_ca = (x509.CertificateBuilder().subject_name(_name("Other")).issuer_name(_name("Other"))
                .public_key(k.public_key()).serial_number(9)
                .not_valid_before(NOW - dt.timedelta(days=1))
                .not_valid_after(NOW + dt.timedelta(days=1))
                .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
                .sign(k, hashes.SHA256()))
    v = AlexaRequestVerifier(roots=[other_ca], fetch=lambda u: leaf.public_bytes(Encoding.PEM),
                             now=lambda: NOW)
    body = b"{}"
    with pytest.raises(VerificationError):
        v.verify(_sign(pki, body), body, "2026-12-10T10:00:00Z")


def test_flask_endpoint(pki, monkeypatch):
    import server

    monkeypatch.setattr(server, "verifier", _verifier(pki))
    client = server.app.test_client()
    event = {
        "version": "1.0",
        "session": {"new": True, "sessionId": "s", "application": {"applicationId": "app"},
                    "user": {"userId": "u"}},
        "context": {"System": {"application": {"applicationId": "app"}, "user": {"userId": "u"},
                               "apiEndpoint": "https://api"}},
        "request": {"type": "LaunchRequest", "requestId": "r", "locale": "en-US",
                    "timestamp": "2026-12-10T10:00:05Z"},
    }
    body = json.dumps(event).encode()
    resp = client.post("/alexa", data=body, headers=_sign(pki, body),
                       content_type="application/json")
    assert resp.status_code == 200
    assert "What should I note" in resp.json["response"]["outputSpeech"]["ssml"]

    resp = client.post("/alexa", data=body, content_type="application/json")
    assert resp.status_code == 400
