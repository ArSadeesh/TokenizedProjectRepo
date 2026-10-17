import base64
import gzip

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from gap.recorders.deribit import channels_for
from gap.recorders.kalshi_auth import auth_headers, sign
from gap.recorders.writer import JsonlWriter, raw_path, read_jsonl


def test_signature_verifies_and_ignores_the_query_string():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    sig = base64.b64decode(sign(key, 1_700_000_000_000, "get", "/trade-api/ws/v2?x=1"))
    key.public_key().verify(
        sig, b"1700000000000GET/trade-api/ws/v2",
        padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.DIGEST_LENGTH),
        hashes.SHA256())
    h = auth_headers("abc", key, "GET", "/trade-api/ws/v2", timestamp_ms=1)
    assert set(h) == {"KALSHI-ACCESS-KEY", "KALSHI-ACCESS-SIGNATURE", "KALSHI-ACCESS-TIMESTAMP"}


def test_writer_appends_and_reader_skips_a_torn_line(tmp_path):
    from datetime import date
    path = raw_path("kalshi", date(2026, 10, 16), "book", tmp_path)
    with JsonlWriter(path) as w:
        w.write({"a": 1}, recv_ms=1)
    with JsonlWriter(path) as w:           # a restarted recorder appends
        w.write({"a": 2}, recv_ms=2)
    with gzip.open(path, "at") as f:       # killed mid-line
        f.write('{"recv_ms": 3, "msg": {"a"')
    assert [r["msg"]["a"] for r in read_jsonl(path)] == [1, 2]


def test_reader_survives_a_file_cut_off_mid_write(tmp_path):
    from datetime import date
    path = raw_path("deribit", date(2026, 10, 16), "book", tmp_path)
    with JsonlWriter(path) as w:
        for i in range(50):
            w.write({"i": i}, recv_ms=i)
    data = path.read_bytes()
    path.write_bytes(data[: len(data) - 10])   # no gzip trailer
    got = [r["msg"]["i"] for r in read_jsonl(path)]
    assert got == list(range(len(got))) and len(got) > 0


def test_deribit_channels():
    ch = channels_for(["BTC-16OCT26-100000-C"])
    assert "book.BTC-16OCT26-100000-C.none.10.100ms" in ch
    assert "deribit_price_index.btc_usd" in ch
