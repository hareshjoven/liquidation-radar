import base64
import gzip
import hashlib
import json
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM, ChaCha20Poly1305
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from radar import miners, timelock as t

# drand quicknet, rounds 1000 and 35117083: https://api.drand.sh/v2/beacons/quicknet/rounds/1000
SIG = bytes.fromhex("b44679b9a59af2ec876b1a6b1ad52ea9b1615fc3982b19576350f93447cb1125e342b73a8dd2bacbe47e4b6b63ed5e39")
GENERATOR = bytes.fromhex("93e02b6052719f607dacd3a088274f65596bd0d09920b61ab5da61bbdc7f5049334cf11213945d57e5ac7d055d042b7e"
                          "024aa2b2f08f0a91260805272dc51051c6e47ad4fa403b02b4510b647ae3d1770bac0326a805bbefd48056c8c121bdb8")
HK, OWNER = "5CQ7SYWynxKhADqLz75YfgT9vti9vB55KGANbvzKAQgqBP6f", "ab" * 32
SAID = {"hotkey": HK, "ETHLBFGS": [.1, .2, .4, .2, .1] + [0] * 12, "BTCLBFGS": [.05, .15, .3, .3, .2] + [0] * 12, "pad": "x" * 200}
vec = lambda b: struct.pack("<Q", len(b)) + b


def lock(message: bytes, long: bool = False) -> bytes:
    """Sealed with the simplest possible randomness, r = 1. Fine for a test, useless as a secret."""
    raw = b"".join(c.to_bytes(48, "little") for six in t.pairing(t.g1(SIG), t.g2(GENERATOR)) for two in six for c in two)
    sigma, key, nonce = b"s" * 32, b"k" * 32, b"n" * 12
    v, w = t._xor(sigma, hashlib.sha256(raw).digest()), t._xor(key, hashlib.sha256(sigma).digest())
    return GENERATOR + (vec(v) + vec(w) if long else v + w) + vec(vec(AESGCM(key).encrypt(nonce, message, b"")) + vec(nonce))


def envelope(said: dict = SAID, hk: str = HK) -> dict:
    ske, key, nonce = b"\7" * 32, b"\11" * 32, b"\3" * 12
    pke = X25519PrivateKey.from_private_bytes(ske).public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    bound = hashlib.sha256(b":".join([HK.encode(), b"1000", bytes.fromhex(OWNER), pke])).digest()
    return {"hk": hk, "round": 1000, "owner": OWNER, "pke": pke.hex(), "time": lock((ske + key).hex().encode()).hex(), "nonce": nonce.hex(),
            "text": ChaCha20Poly1305(key).encrypt(nonce, json.dumps(said).encode(), bound).hex()}


class Lock(unittest.TestCase):
    def test_the_pairing_is_bilinear(self):
        (x, y), q = t.g1(SIG), t.g2(GENERATOR)
        one = t.pairing((x, y), q)
        s = 3 * x * x * pow(2 * y, -1, t.P) % t.P
        x2 = (s * s - 2 * x) % t.P
        self.assertEqual(t.pairing((x2, (s * (x - x2) - y) % t.P), q), t.mul12(one, one))
        self.assertEqual(t.mul12(t.pairing((x, t.P - y), q), one), t.ONE12)
        self.assertNotEqual(one, t.ONE12)

    def test_both_layouts_open_and_nothing_else_does(self):
        for long in (False, True):
            self.assertEqual(t.unlock(lock(b"hello", long), SIG), b"hello")
        good = lock(b"hello")
        wrong = bytes([SIG[0] ^ 0x20]) + SIG[1:]
        for data, sig in [(good, wrong), (good[:-30], SIG), (good[:200], SIG), (b"", SIG), (bytes(400), SIG), (good, b""),
                          (good[:130] + bytes([good[130] ^ 1]) + good[131:], SIG), (good[:96] + good[96:160] + b"\xff" * 8 + good[168:], SIG)]:
            with self.assertRaises(Exception):
                t.unlock(data, sig)

    def test_rounds_and_times_agree(self):
        self.assertEqual(t.opens_at(1), 1692803367)
        for n in (1, 1000, 35117083):
            self.assertEqual(t.round_at(t.opens_at(n)), n)


class Log(unittest.TestCase):
    def test_an_envelope_only_opens_for_its_own_miner(self):
        self.assertEqual(miners.open_one(envelope(), SIG), SAID)
        for bad in (envelope(hk=HK[:-1] + "g"), envelope() | {"round": 1001}, envelope() | {"owner": "cd" * 32}, envelope(SAID | {"hotkey": "other"})):
            with self.assertRaises(Exception):
                miners.open_one(bad, SIG)

    def test_only_real_forecasts_count(self):
        rest = [0] * 12
        self.assertEqual(miners.five([.1, .2, .4, .2, .1] + rest), [.1, .2, .4, .2, .1])
        for bad in (None, "text", [], [.2] * 5, [.5] * 5 + rest, [1.2, -.2, 0, 0, 0] + rest, [float("nan")] * 5 + rest, [None] * 17, {"a": 1}):
            self.assertIsNone(miners.five(bad))

    def test_each_batch_is_chained_and_opened_once(self):
        broken, future = envelope() | {"hk": "B" * 48, "text": "00" * 40}, envelope() | {"hk": "C" * 48, "round": 10 ** 9}
        batch = {HK: envelope(), "B" * 48: broken, "C" * 48: future, "D" * 48: envelope()}
        with tempfile.TemporaryDirectory() as home, mock.patch.multiple(miners, HOME=Path(home), places=lambda: {k: k for k in batch}, fetch=batch.get, signature=lambda n: SIG):
            first = miners.capture()
            self.assertEqual(first["miners"], 3)  # the last one claims to be somebody else
            self.assertEqual(hashlib.sha256(gzip.decompress((Path(home) / first["file"]).read_bytes())).hexdigest(), first["sha256"])
            second = miners.capture()
            line = (Path(home) / "log.jsonl").read_bytes().splitlines()[0]
            self.assertEqual(second["before"], hashlib.sha256(line).hexdigest())
            self.assertEqual(miners.open_ripe(), 2)
            self.assertEqual(miners.open_ripe(), 0)
            rows = [json.loads(r) for r in (Path(home) / "opened.jsonl").read_text().splitlines()]
            self.assertEqual([r["btc"] for r in rows if r["hk"] == HK], [[.05, .15, .3, .3, .2]])
            self.assertIn("error", next(r for r in rows if r["hk"] != HK))

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_the_browser_opens_the_same_envelope(self):
        pack = lambda h: base64.b64encode(bytes.fromhex(h)).decode()
        e = envelope()
        sent = {**e, "lock": pack(e["time"]), "nonce": pack(e["nonce"]), "text": pack(e["text"])}
        long = {**sent, "lock": base64.b64encode(lock((b"\7" * 32 + b"\11" * 32).hex().encode(), True)).decode()}
        bad = [{**sent, "hk": HK[:-1] + "g"}, {**sent, "round": 1001}, {**sent, "text": pack(e["text"][:-2] + "00")}, {**sent, "lock": pack(e["time"][:300])}]
        code = Path("radar/opener.js").read_text(encoding="utf8") + """
;(async()=>{const [good,bad,sig]=JSON.parse(require('fs').readFileSync(0));const out=[];for(const e of good)out.push(await opener.open(e,sig));
let refused=0;for(const e of bad)await opener.open(e,sig).catch(()=>refused++);console.log(JSON.stringify([out,refused]))})()"""
        run = subprocess.run(["node", "-e", code], input=json.dumps([[sent, long], bad, SIG.hex()]), capture_output=True, encoding="utf8", check=True, timeout=60)
        self.assertEqual(json.loads(run.stdout), [[SAID, SAID], len(bad)])


if __name__ == "__main__":
    unittest.main()
