from datetime import datetime, timedelta, timezone
from ipaddress import ip_address
from pathlib import Path
import secrets
import socket

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID


BASE_DIR = Path(__file__).resolve().parent
CERT_DIR = BASE_DIR / "certs"
CA_CERT_PATH = CERT_DIR / "lan-ca.crt"
CA_KEY_PATH = CERT_DIR / "lan-ca.key"
SERVER_CERT_PATH = CERT_DIR / "lan-server.crt"
SERVER_KEY_PATH = CERT_DIR / "lan-server.key"
APP_SECRET_PATH = CERT_DIR / "flask-secret.key"


def _lan_ip():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("192.0.2.1", 80))
        address = sock.getsockname()[0]
        if not address.startswith("127."):
            return address
    except OSError:
        pass
    finally:
        sock.close()

    for result in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
        address = result[4][0]
        if not address.startswith("127.") and not address.startswith("169.254."):
            return address
    return "127.0.0.1"


def _write_private_key(path, key):
    path.write_bytes(key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ))


def load_app_secret():
    CERT_DIR.mkdir(exist_ok=True)
    if not APP_SECRET_PATH.exists():
        APP_SECRET_PATH.write_text(secrets.token_hex(32), encoding="ascii")
    return APP_SECRET_PATH.read_text(encoding="ascii").strip()


def _utcnow_naive():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def ensure_certificates():
    CERT_DIR.mkdir(exist_ok=True)
    ca_exists = CA_CERT_PATH.exists() or CA_KEY_PATH.exists()
    if ca_exists and not (CA_CERT_PATH.exists() and CA_KEY_PATH.exists()):
        raise RuntimeError(
            "The local CA certificate/key pair is incomplete. Restore both files "
            "from backup; do not replace the CA key after trusting its certificate."
        )

    if not ca_exists:
        ca_key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
        ca_name = x509.Name([
            x509.NameAttribute(NameOID.COMMON_NAME, "Scholar Analytics Offline LAN CA"),
        ])
        now = _utcnow_naive()
        ca_cert = (
            x509.CertificateBuilder()
            .subject_name(ca_name)
            .issuer_name(ca_name)
            .public_key(ca_key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=5))
            .not_valid_after(now + timedelta(days=3650))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(
                x509.KeyUsage(
                    digital_signature=True,
                    content_commitment=False,
                    key_encipherment=False,
                    data_encipherment=False,
                    key_agreement=False,
                    key_cert_sign=True,
                    crl_sign=True,
                    encipher_only=False,
                    decipher_only=False,
                ),
                critical=True,
            )
            .add_extension(
                x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()),
                critical=False,
            )
            .sign(ca_key, hashes.SHA256())
        )
        _write_private_key(CA_KEY_PATH, ca_key)
        CA_CERT_PATH.write_bytes(ca_cert.public_bytes(serialization.Encoding.PEM))
    else:
        ca_key = serialization.load_pem_private_key(CA_KEY_PATH.read_bytes(), password=None)
        ca_cert = x509.load_pem_x509_certificate(CA_CERT_PATH.read_bytes())
        if ca_cert.public_key().public_numbers() != ca_key.public_key().public_numbers():
            raise RuntimeError("The local CA certificate does not match its private key.")

    lan_ip = _lan_ip()
    server_cert_needs_refresh = not (SERVER_CERT_PATH.exists() and SERVER_KEY_PATH.exists())
    if not server_cert_needs_refresh:
        try:
            server_cert = x509.load_pem_x509_certificate(SERVER_CERT_PATH.read_bytes())
            sans = server_cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
            server_ips = {str(item) for item in sans.get_values_for_type(x509.IPAddress)}
            server_cert_needs_refresh = (
                lan_ip not in server_ips
                or server_cert.not_valid_after_utc <= datetime.now(timezone.utc) + timedelta(days=30)
            )
        except (ValueError, x509.ExtensionNotFound):
            server_cert_needs_refresh = True

    if server_cert_needs_refresh:
        server_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        server_name = x509.Name([
            x509.NameAttribute(NameOID.COMMON_NAME, lan_ip),
        ])
        now = _utcnow_naive()
        san_names = [
            x509.DNSName("localhost"),
            x509.IPAddress(ip_address("127.0.0.1")),
        ]
        if lan_ip != "127.0.0.1":
            san_names.append(x509.IPAddress(ip_address(lan_ip)))
        server_cert = (
            x509.CertificateBuilder()
            .subject_name(server_name)
            .issuer_name(ca_cert.subject)
            .public_key(server_key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=5))
            .not_valid_after(now + timedelta(days=397))
            .add_extension(x509.SubjectAlternativeName(san_names), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(
                x509.KeyUsage(
                    digital_signature=True,
                    content_commitment=False,
                    key_encipherment=True,
                    data_encipherment=False,
                    key_agreement=False,
                    key_cert_sign=False,
                    crl_sign=False,
                    encipher_only=False,
                    decipher_only=False,
                ),
                critical=True,
            )
            .add_extension(
                x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]),
                critical=False,
            )
            .add_extension(
                x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()),
                critical=False,
            )
            .sign(ca_key, hashes.SHA256())
        )
        _write_private_key(SERVER_KEY_PATH, server_key)
        SERVER_CERT_PATH.write_bytes(server_cert.public_bytes(serialization.Encoding.PEM))

    return SERVER_CERT_PATH, SERVER_KEY_PATH


if __name__ == "__main__":
    certificate, private_key = ensure_certificates()
    print(f"HTTPS certificate: {certificate}")
    print(f"HTTPS private key: {private_key}")
    print(f"Client trust certificate: {CA_CERT_PATH}")
