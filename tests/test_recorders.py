import base64

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from gap.recorders.deribit import channels_for
from gap.recorders.kalshi_auth import auth_headers, sign


def test_signature_verifies_and_ignores_the_query_string():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    sig = base64.b64decode(sign(key, 1_700_000_000_000, "get", "/trade-api/ws/v2?x=1"))
    key.public_key().verify(
        sig, b"1700000000000GET/trade-api/ws/v2",
        padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.DIGEST_LENGTH),
        hashes.SHA256())
    h = auth_headers("abc", key, "GET", "/trade-api/ws/v2", timestamp_ms=1)
    assert set(h) == {"KALSHI-ACCESS-KEY", "KALSHI-ACCESS-SIGNATURE", "KALSHI-ACCESS-TIMESTAMP"}


def test_deribit_channels():
    ch = channels_for(["BTC-16OCT26-100000-C"])
    assert "book.BTC-16OCT26-100000-C.none.10.100ms" in ch
    assert "deribit_price_index.btc_usd" in ch
