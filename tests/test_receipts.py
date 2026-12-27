"""ic receipt verify: genuine receipts pass, and nothing else ever does.

RECEIPT was made by the gateway's own code (ic-gateway, ic_gateway/receipts.py) with the key of
RFC 8032's first test, so both sides are held to one example.
"""

from __future__ import annotations

import json
import re
from typing import Any

import httpx
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from typer.testing import CliRunner

from infinitecompute import cli, receipts
from infinitecompute.receipts import _b64 as b64
from infinitecompute.receipts import _unb64 as unb64

SEED = bytes.fromhex("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60")
OTHER_SEED = bytes.fromhex("4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb")
X = "11qYAYKxCrfVS_7TyWQHOg7hcvPapiMlrwIaaPcHURo"
KID = "kPrK_qmxVWaYVA9wwBF6Iuo3vVzz7TxHCTwXBygrS4k"
KEY = {"kty": "OKP", "crv": "Ed25519", "x": X, "kid": KID, "use": "sig", "alg": "EdDSA"}
RECEIPT = (
    "eyJhbGciOiJFZERTQSIsImtpZCI6ImtQcktfcW14VldhWVZBOXd3QkY2SXVvM3ZWeno3VHhIQ1R3WEJ5Z3JTNGsifQ."
    "eyJ2IjoxLCJpZCI6InJlcS0xIiwiaWF0IjoxODAwMDAwMDAwLCJtb2RlbCI6ImdwdC1vc3MtMjBiIiwic2l0ZSI6Im1vbnRyZWFs"
    "IiwiY291bnRyeSI6IkNBIiwib3duZXIiOiJvd24iLCJnYXRld2F5IjoiZ29vZ2xlLWNsb3VkLW1vbnRyZWFsIiwic3RvcmVkIjpm"
    "YWxzZX0."
    "GsJY6BJFjibREdVIAgZDIw7oH6MqXQI4wcY7rcQedeXl00giDKhCttVqJl0o4RwsJW32FChzUqOQtKCfXmcwDQ"
)
CLAIMS = {
    "v": 1, "id": "req-1", "iat": 1_800_000_000, "model": "gpt-oss-20b", "site": "montreal", "country": "CA",
    "owner": "own", "gateway": "google-cloud-montreal", "stored": False,
}  # fmt: skip


def part(value: Any) -> str:
    return b64(value if isinstance(value, bytes) else json.dumps(value).encode())


def sign(header: Any, payload: Any, seed: bytes = SEED) -> str:
    """A correctly signed token, whatever it says."""
    signed = f"{part(header)}.{part(payload)}"
    return f"{signed}.{b64(Ed25519PrivateKey.from_private_bytes(seed).sign(signed.encode()))}"


HEAD = {"alg": "EdDSA", "kid": KID}
HEAD_PART, PAYLOAD_PART, SIG_PART = RECEIPT.split(".")


@pytest.fixture
def web(monkeypatch):
    """The key set's address. Set .answer; .seen holds the requests."""

    class Web:
        seen: list[httpx.Request] = []
        answer = httpx.Response(200, json={"keys": [KEY]})

        def __call__(self, request: httpx.Request) -> httpx.Response:
            self.seen.append(request)
            if isinstance(self.answer, Exception):
                raise self.answer
            return self.answer

    server = Web()
    server.seen = []
    monkeypatch.setenv(cli.KEY_ENV, "ic_ck_must_not_leave")
    monkeypatch.setattr(cli.state, "transport", httpx.MockTransport(server))
    return server


def verify(*args: str, stdin: bytes | str | None = None):
    return CliRunner().invoke(cli.app, ["receipt", "verify", *args], input=stdin)


def refused(out, exit_code: int = 1) -> str:
    """Nothing on stdout, no traceback, and the word "valid" nowhere."""
    assert out.exit_code == exit_code, out.output
    assert out.stdout == "" and "valid" not in out.stderr.lower() and "Traceback" not in out.output
    return out.stderr


# --- the same vectors as the gateway -------------------------------------------------------


@pytest.mark.parametrize(
    "public,message,signature",
    [  # RFC 8032 section 7.1, tests 1 to 3
        (
            "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a",
            "",
            "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e06522490155"
            "5fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b",
        ),
        (
            "3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c",
            "72",
            "92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da"
            "085ac1e43e15996e458f3613d0f11d8c387b2eaeb4302aeeb00d291612bb0c00",
        ),
        (
            "fc51cd8e6218a1a38da47ed00230f0580816ed13ba3303ac5deb911548908025",
            "af82",
            "6291d657deec24024827e69c3abe01a30ce548a284743a445e3680d7db5ac3ac"
            "18ff9b538d16f290ae67f760984dc6594a7c15e9716ed28dc027beceea1ec40a",
        ),
    ],
)
def test_rfc_8032_vectors(public, message, signature):
    p, m, s = (bytes.fromhex(v) for v in (public, message, signature))
    assert receipts.signature_ok(p, s, m)
    assert not receipts.signature_ok(p, s, m + b"x")
    assert not receipts.signature_ok(p, s[:-1] + b"\x01", m)


def test_thumbprint_is_rfc_7638():
    assert receipts.thumbprint(X) == KID  # RFC 8037, appendix A


def test_the_gateways_receipt():
    result = receipts.verify(RECEIPT, [KEY])
    assert (result.claims, result.kid) == (CLAIMS, KID)


# --- what a person sees --------------------------------------------------------------------


def test_a_genuine_receipt(web):
    out = verify(RECEIPT)
    assert out.exit_code == 0, out.output
    assert out.stdout.startswith("Valid receipt\n")
    signed_at = "2027-01-15 08:00:00 UTC"
    for shown in ("req-1", signed_at, "gpt-oss-20b", "montreal (CA)", "Infinite Compute", KID):
        assert shown in out.stdout
    assert "isn't independent proof" in out.stdout and "when the answer starts" in out.stdout
    assert [str(r.url) for r in web.seen] == [receipts.KEYS_URL]
    assert "authorization" not in web.seen[0].headers  # the API key stays here


def test_json(web):
    out = json.loads(verify(RECEIPT, "--json").stdout)
    assert (out["valid"], out["receipt"], out["kid"]) == (True, CLAIMS, KID)
    assert out["keys_from"] == receipts.KEYS_URL
    assert "independent" in out["does_not_prove"]


def test_a_partner_site(web):
    out = verify(sign(HEAD, {**CLAIMS, "owner": "partner"}))
    assert "a partner" in out.stdout


# --- where the receipt and the keys come from ----------------------------------------------


@pytest.mark.parametrize("text", [RECEIPT, RECEIPT + "\n", f"x-ic-receipt: {RECEIPT}\r\n"])
def test_from_a_file_or_stdin(web, tmp_path, text):
    f = tmp_path / "receipt.txt"
    f.write_text(text)
    assert verify("--file", str(f)).exit_code == 0
    assert verify("-", stdin=text).exit_code == 0


def saved(*headers: str, before: str = "", body: bytes = b'{"id": "c1"}') -> bytes:
    head = "\r\n".join(["HTTP/2 200 ", "content-type: application/json", *headers])
    return before.encode() + head.encode() + b"\r\n\r\n" + body


@pytest.mark.parametrize(
    "before",
    ["", "HTTP/1.1 200 Connection established\r\n\r\n", "HTTP/1.1 100 Continue\r\n\r\n"],
)
def test_from_a_saved_response(web, tmp_path, before):
    f = tmp_path / "out.txt"
    f.write_bytes(saved(f"X-IC-Receipt: {RECEIPT}", before=before, body=b"\xff\xfe not text"))
    assert verify("--response", str(f)).exit_code == 0
    assert verify("--response", "-", stdin=f.read_bytes()).exit_code == 0


def test_a_receipt_in_the_body_does_not_count(web):
    for body in (f"X-IC-Receipt: {RECEIPT}".encode(), saved(f"X-IC-Receipt: {RECEIPT}")):
        assert "has no X-IC-Receipt" in refused(verify("--response", "-", stdin=saved(body=body)), 3)


def test_a_redirects_receipt_does_not_count(web):
    before = f"HTTP/1.1 302 Found\r\nX-IC-Receipt: {RECEIPT}\r\n\r\n"
    refused(verify("--response", "-", stdin=saved(before=before)), 3)


def test_two_receipt_headers(web):
    twice = saved(f"X-IC-Receipt: {RECEIPT}", f"x-ic-receipt: {RECEIPT}")
    assert "more than one" in refused(verify("--response", "-", stdin=twice))


def test_keys_from_a_file_need_no_network(web, tmp_path):
    f = tmp_path / "keys.json"
    f.write_text(json.dumps({"keys": [KEY]}))
    out = verify(RECEIPT, "--keys", str(f))
    assert out.exit_code == 0 and not web.seen
    assert str(f) in out.stdout and "If the keys you gave are Infinite Compute's" in out.stdout


@pytest.mark.parametrize(
    "args",
    [
        (),
        (RECEIPT, "--file", "x"),
        ("--file", "/nonexistent/receipt"),
        (RECEIPT, "--keys", "/nonexistent/keys"),
        (RECEIPT, "--keys", "http://example.com/keys.json"),
    ],
)
def test_wrong_usage(web, args):
    out = verify(*args)
    assert out.exit_code == 2 and out.stdout == "" and not web.seen


def test_a_response_without_headers_is_wrong_usage(web):
    out = verify("--response", "-", stdin='{"id": "c1"}')
    # On GitHub the message is coloured and wrapped in a box: compare its plain words.
    words = " ".join(re.sub(r"\x1b\[[0-9;]*m|[│╭╮╰╯─]", " ", out.stderr).split())
    assert out.exit_code == 2 and "curl -i" in words


@pytest.mark.parametrize(
    "answer,exit_code,code",
    [
        (httpx.ConnectError("refused"), 1, "unreachable"),
        (httpx.Response(404, json={}), 3, "not_found"),
        (httpx.Response(500), 1, "http_error"),
        (httpx.Response(302, headers={"location": "https://elsewhere.test/"}), 1, "http_error"),
        (httpx.Response(200, text="<html>"), 1, "bad_keys"),
        (httpx.Response(200, json=[KEY]), 1, "bad_keys"),
        (httpx.Response(200, json={"keys": "x"}), 1, "bad_keys"),
        (httpx.Response(200, json={"keys": ["x"]}), 1, "bad_keys"),
        (httpx.Response(200, json={"keys": [KEY, KEY]}), 1, "bad_keys"),
        (httpx.Response(200, json={"keys": [{**KEY, "x": "AA"}]}), 1, "bad_keys"),
        (httpx.Response(200, json={"keys": [{**KEY, "x": None}]}), 1, "bad_keys"),
    ],
)
def test_without_usable_keys_nothing_is_checked(web, answer, exit_code, code):
    web.answer = answer
    err = json.loads(refused(verify(RECEIPT, "--json"), exit_code))["error"]
    assert err["code"] == code and err["message"].startswith("not checked")


def test_a_key_that_is_not_its_id(web):
    """Somebody else's key listed under our key id."""
    theirs = b64(Ed25519PrivateKey.from_private_bytes(OTHER_SEED).public_key().public_bytes_raw())
    web.answer = httpx.Response(200, json={"keys": [{**KEY, "x": theirs}]})
    assert "doesn't match its key id" in refused(verify(sign(HEAD, CLAIMS, OTHER_SEED)))


# --- everything that must be refused -------------------------------------------------------

UNSIGNED = part({"alg": "none", "kid": KID})


@pytest.mark.parametrize(
    "receipt,says",
    [
        (f"{UNSIGNED}.{PAYLOAD_PART}.", "isn't signed"),
        (f"{UNSIGNED}.{PAYLOAD_PART}.{SIG_PART}", "isn't signed"),
        (sign({"alg": "NONE", "kid": KID}, CLAIMS), "isn't signed"),
        (sign({"alg": "HS256", "kid": KID}, CLAIMS), "wrong signature algorithm"),
        (sign({"alg": "eddsa", "kid": KID}, CLAIMS), "wrong signature algorithm"),
        (sign({"alg": ["EdDSA"], "kid": KID}, CLAIMS), "isn't signed"),
        (sign({"kid": KID}, CLAIMS), "names no signature algorithm"),
        (sign({**HEAD, "crit": ["x"]}, CLAIMS), "doesn't know"),
        (sign({"alg": "EdDSA"}, CLAIMS), "doesn't name the key"),
        (sign({"alg": "EdDSA", "kid": 7}, CLAIMS), "doesn't name the key"),
        (sign({"alg": "EdDSA", "kid": "nobody"}, CLAIMS), "isn't in the key set"),
        (sign(HEAD, CLAIMS, OTHER_SEED), "doesn't match"),
        (sign({**HEAD, "jwk": {**KEY, "x": "theirs"}}, CLAIMS, OTHER_SEED), "doesn't match"),
        (f"{HEAD_PART}.{part({**CLAIMS, 'country': 'US'})}.{SIG_PART}", "doesn't match"),
        (f"{part({**HEAD, 'typ': 'JWT'})}.{PAYLOAD_PART}.{SIG_PART}", "doesn't match"),
        (f"{HEAD_PART}.{PAYLOAD_PART}.{b64(unb64(SIG_PART)[:-1])}", "doesn't match"),
        (f"{HEAD_PART}.{PAYLOAD_PART}.", "doesn't match"),
        (f"{HEAD_PART}.{PAYLOAD_PART}.!!", "signature can't be read"),
        (f"{HEAD_PART}.{PAYLOAD_PART}", "exactly three parts"),
        (f"{RECEIPT}.{SIG_PART}", "exactly three parts"),
        (f"{RECEIPT}.", "exactly three parts"),
        (f"{RECEIPT}, {RECEIPT}", "exactly three parts"),
        ("", "exactly three parts"),
        ("a.b.c", "header can't be read"),
        ("..", "header can't be read"),
        ("é.é.é", "characters"),
        (sign(b'{"alg":"none","alg":"EdDSA","kid":"' + KID.encode() + b'"}', CLAIMS), "header can't be read"),
        (sign(b"[]", CLAIMS), "header can't be read"),
        ("A" * 20_000, "too long"),
        (sign(HEAD, b"not json"), "contents can't be read"),
        (sign(HEAD, b'{"v":1,"country":"US","country":"CA"}'), "contents can't be read"),
        (sign(HEAD, b"[" * 5_000), "contents can't be read"),
        (sign(HEAD, {**CLAIMS, "v": 2}), "version"),
        (sign(HEAD, {**CLAIMS, "v": True}), "version"),
        (sign(HEAD, {k: v for k, v in CLAIMS.items() if k != "country"}), "missing"),
        (sign(HEAD, {**CLAIMS, "stored": "no"}), "missing"),
        (sign(HEAD, {**CLAIMS, "iat": True}), "missing"),
        (sign(HEAD, {**CLAIMS, "owner": "somebody"}), "who runs the site"),
    ],
)
def test_refused(web, receipt, says):
    assert says in refused(verify("-", stdin=receipt))
    error = json.loads(refused(verify("-", "--json", stdin=receipt)))["error"]
    assert error["code"] == "receipt_rejected" and says in error["message"]


@pytest.mark.parametrize(
    "change,says",
    [
        ({"kty": "RSA"}, "wrong type"),
        ({"kty": "EC", "crv": "P-256"}, "wrong type"),
        ({"crv": "X25519"}, "wrong type"),
        ({"alg": "ES256"}, "isn't for signing"),
        ({"use": "enc"}, "isn't for signing"),
    ],
)
def test_the_wrong_kind_of_key(web, change, says):
    web.answer = httpx.Response(200, json={"keys": [{**KEY, **change}]})
    assert says in refused(verify(RECEIPT))


def test_every_altered_character_is_noticed():
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
    places = [(i, c) for i in range(len(RECEIPT)) for c in "A_.=" if RECEIPT[i] != c]
    altered = [RECEIPT[:i] + c + RECEIPT[i + 1 :] for i, c in places]
    # the last character carries spare bits: other spellings of the same signature don't pass either
    altered += [RECEIPT[:-1] + c for c in alphabet if c != RECEIPT[-1]]
    for t in altered:
        with pytest.raises(receipts.BadReceipt):
            receipts.verify(t, [KEY])


def test_old_keys_still_count_after_a_rotation(web):
    x = b64(Ed25519PrivateKey.from_private_bytes(OTHER_SEED).public_key().public_bytes_raw())
    new = {**KEY, "x": x, "kid": receipts.thumbprint(x)}
    web.answer = httpx.Response(200, json={"keys": [new, KEY]})
    assert verify(RECEIPT).exit_code == 0
    assert verify(sign({"alg": "EdDSA", "kid": new["kid"]}, CLAIMS, OTHER_SEED)).exit_code == 0


def test_only_one_spelling_of_base64url():
    assert unb64(b64(b"\x00\xff")) == b"\x00\xff"
    for bad in ("AP8=", "AP9", "A P8", "A"):
        with pytest.raises(ValueError):
            unb64(bad)
