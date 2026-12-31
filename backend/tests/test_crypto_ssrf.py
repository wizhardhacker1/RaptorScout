from app.crypto import decrypt_secret, encrypt_secret, rotate_secret
from app.ssrf import SSRFError, validate_public_url
import pytest


def test_encryption_round_trip():
    token = encrypt_secret("portal-password-value")
    assert token.startswith("v1:")
    assert decrypt_secret(token) == "portal-password-value"
    rotated, ver = rotate_secret(token)
    assert ver == 1
    assert decrypt_secret(rotated) == "portal-password-value"


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/admin",
        "http://localhost/secret",
        "http://169.254.169.254/latest/meta-data",
        "http://10.0.0.5/internal",
        "http://192.168.1.9/x",
        "http://[::1]/",
        "file:///etc/passwd",
        "http://metadata.google.internal/",
    ],
)
def test_ssrf_blocks_private(url):
    with pytest.raises(SSRFError):
        validate_public_url(url)


def test_ssrf_allows_public_https():
    # Literal public address: this environment's DNS sink maps names into 198.18.0.0/15.
    validate_public_url("https://1.1.1.1/")
