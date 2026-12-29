"""Short-lived self-signed certificates for WOOD's private LAN listeners."""
from datetime import datetime, timedelta, timezone
from ipaddress import IPv4Address
from pathlib import Path
import os


def certificate(host, root):
    """Write a certificate/key pair and return its SHA-256 fingerprint."""
    try:
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import ec
    except ImportError:
        raise RuntimeError("TLS support is unavailable") from None

    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "WOOD")])
    now = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().issuer_name(name).subject_name(name)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=5)).not_valid_after(now + timedelta(days=1))
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(IPv4Address(host))]), False)
            .sign(key, hashes.SHA256()))
    root = Path(root)
    (root / "cert").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    # The private key is only needed by the local TLS listener.
    descriptor = os.open(root / "key", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(key.private_bytes(serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    return cert.fingerprint(hashes.SHA256()).hex()
