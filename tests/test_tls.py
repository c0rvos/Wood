from ipaddress import IPv4Address
import os

from cryptography import x509
from cryptography.hazmat.primitives import hashes

from backend.tls import certificate


def test_certificate_has_ip_san_and_matching_fingerprint(tmp_path):
    fingerprint = certificate("192.168.1.20", tmp_path)
    cert = x509.load_pem_x509_certificate((tmp_path / "cert").read_bytes())
    assert fingerprint == cert.fingerprint(hashes.SHA256()).hex()
    san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    assert san.get_values_for_type(x509.IPAddress) == [IPv4Address("192.168.1.20")]
    if os.name != "nt":
        assert (tmp_path / "key").stat().st_mode & 0o777 == 0o600
