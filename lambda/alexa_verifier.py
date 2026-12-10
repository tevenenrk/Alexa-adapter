"""Weryfikacja, że żądanie HTTP naprawdę pochodzi od Alexy (wymagane dla własnego serwera).

Implementuje kroki z dokumentacji Amazona "Verify that the request was sent by Alexa":
adres certyfikatu, łańcuch certyfikatów, nazwa echo-api.amazon.com, podpis
nagłówka Signature-256 i świeżość znacznika czasu (150 s).
"""

from __future__ import annotations

import base64
import datetime as dt
import posixpath
import threading
from typing import Callable, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import requests
from cryptography import x509
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.x509.verification import PolicyBuilder, Store

ALEXA_CERT_SAN = "echo-api.amazon.com"
MAX_TIMESTAMP_SKEW = dt.timedelta(seconds=150)


class VerificationError(Exception):
    pass


def validate_cert_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme.lower() != "https":
        raise VerificationError("SignatureCertChainUrl musi być https")
    if (parsed.hostname or "").lower() != "s3.amazonaws.com":
        raise VerificationError("Zły host SignatureCertChainUrl")
    if parsed.port not in (None, 443):
        raise VerificationError("Zły port SignatureCertChainUrl")
    if not posixpath.normpath(parsed.path).startswith("/echo.api/"):
        raise VerificationError("Zła ścieżka SignatureCertChainUrl")


def _default_roots() -> List[x509.Certificate]:
    import certifi

    with open(certifi.where(), "rb") as fh:
        return x509.load_pem_x509_certificates(fh.read())


class AlexaRequestVerifier:
    def __init__(self, roots: Optional[List[x509.Certificate]] = None,
                 fetch: Optional[Callable[[str], bytes]] = None,
                 now: Optional[Callable[[], dt.datetime]] = None) -> None:
        self._roots = roots
        self._fetch = fetch or self._http_fetch
        self._now = now or (lambda: dt.datetime.now(dt.timezone.utc))
        self._cache: Dict[str, Tuple[x509.Certificate, List[x509.Certificate]]] = {}
        self._lock = threading.Lock()

    @staticmethod
    def _http_fetch(url: str) -> bytes:
        resp = requests.get(url, timeout=5)
        resp.raise_for_status()
        return resp.content

    def _chain(self, url: str) -> Tuple[x509.Certificate, List[x509.Certificate]]:
        with self._lock:
            if url in self._cache:
                return self._cache[url]
        certs = x509.load_pem_x509_certificates(self._fetch(url))
        if not certs:
            raise VerificationError("Pusty łańcuch certyfikatów")
        chain = (certs[0], certs[1:])
        with self._lock:
            self._cache[url] = chain
        return chain

    def _check_chain(self, leaf: x509.Certificate, intermediates: List[x509.Certificate]) -> None:
        if self._roots is None:
            self._roots = _default_roots()
        verifier = (PolicyBuilder().store(Store(self._roots)).time(self._now())
                    .build_server_verifier(x509.DNSName(ALEXA_CERT_SAN)))
        try:
            verifier.verify(leaf, intermediates)
        except Exception as exc:  # VerificationError z cryptography
            raise VerificationError(f"Niepoprawny certyfikat Alexy: {exc}") from exc

    def verify(self, headers, body: bytes, timestamp: Optional[str]) -> None:
        cert_url = headers.get("SignatureCertChainUrl")
        signature = headers.get("Signature-256")
        if not cert_url or not signature:
            raise VerificationError("Brak nagłówków podpisu Alexy")
        validate_cert_url(cert_url)

        leaf, intermediates = self._chain(cert_url)
        self._check_chain(leaf, intermediates)
        try:
            leaf.public_key().verify(base64.b64decode(signature), body,
                                     padding.PKCS1v15(), hashes.SHA256())
        except (InvalidSignature, ValueError) as exc:
            raise VerificationError("Zły podpis żądania") from exc

        if not timestamp:
            raise VerificationError("Brak znacznika czasu")
        when = dt.datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        if abs(self._now() - when) > MAX_TIMESTAMP_SKEW:
            raise VerificationError("Żądanie jest za stare")
