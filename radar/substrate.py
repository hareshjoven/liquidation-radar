"""Read Bittensor's chain directly: storage keys, and decoding by the types the chain publishes about itself."""
from __future__ import annotations

import hashlib
import struct
import time

import requests

URLS = ["https://entrypoint-finney.opentensor.ai:443", "https://lite.chain.opentensor.ai:443"]
ARCHIVE = ["https://archive.chain.opentensor.ai:443"]
M64 = 2**64 - 1
P1, P2, P3, P4, P5 = 11400714785074694791, 14029467366897019727, 1609587929392839161, 9650029242287828579, 2870177450012600261


def _rotl(x, r):
    return ((x << r) | (x >> (64 - r))) & M64


def _round(a, x):
    return _rotl((a + x * P2) & M64, 31) * P1 & M64


def xxh64(data: bytes, seed: int = 0) -> int:
    n, i = len(data), 0
    if n >= 32:
        v = [(seed + P1 + P2) & M64, (seed + P2) & M64, seed, (seed - P1) & M64]
        while i <= n - 32:
            for k in range(4):
                v[k] = _round(v[k], int.from_bytes(data[i:i + 8], "little"))
                i += 8
        h = (_rotl(v[0], 1) + _rotl(v[1], 7) + _rotl(v[2], 12) + _rotl(v[3], 18)) & M64
        for x in v:
            h = ((h ^ _round(0, x)) * P1 + P4) & M64
    else:
        h = (seed + P5) & M64
    h = (h + n) & M64
    while i + 8 <= n:
        h = (_rotl(h ^ _round(0, int.from_bytes(data[i:i + 8], "little")), 27) * P1 + P4) & M64
        i += 8
    if i + 4 <= n:
        h = (_rotl(h ^ int.from_bytes(data[i:i + 4], "little") * P1 & M64, 23) * P2 + P3) & M64
        i += 4
    while i < n:
        h = _rotl(h ^ data[i] * P5 & M64, 11) * P1 & M64
        i += 1
    h = (h ^ h >> 33) * P2 & M64
    h = (h ^ h >> 29) * P3 & M64
    return h ^ h >> 32


def twox(data: bytes, bits: int) -> bytes:
    return b"".join(xxh64(data, s).to_bytes(8, "little") for s in range(bits // 64))


# hasher index in the metadata -> (hash, bytes of hash before the key itself, whether the key follows)
HASHERS = {0: (lambda x: hashlib.blake2b(x, digest_size=16).digest(), 16, False), 1: (lambda x: hashlib.blake2b(x, digest_size=32).digest(), 32, False),
           2: (lambda x: hashlib.blake2b(x, digest_size=16).digest() + x, 16, True), 3: (lambda x: twox(x, 128), 16, False),
           4: (lambda x: twox(x, 256), 32, False), 5: (lambda x: twox(x, 64) + x, 8, True), 6: (lambda x: x, 0, True)}
PRIMITIVES = ["bool", "char", "str", "u8", "u16", "u32", "u64", "u128", "u256", "i8", "i16", "i32", "i64", "i128", "i256"]


class Bytes:
    def __init__(self, data: bytes, at: int = 0):
        self.data, self.at = data, at

    def take(self, n: int) -> bytes:
        self.at += n
        if self.at > len(self.data):
            raise ValueError("ran past the end")
        return self.data[self.at - n:self.at]

    def u8(self) -> int:
        return self.take(1)[0]

    def compact(self) -> int:
        first = self.u8()
        mode = first & 3
        if mode == 0:
            return first >> 2
        if mode < 3:
            return int.from_bytes(bytes([first]) + self.take(1 if mode == 1 else 3), "little") >> 2
        return int.from_bytes(self.take((first >> 2) + 4), "little")

    def text(self) -> str:
        return self.take(self.compact()).decode()

    def many(self, read):
        return [read() for _ in range(self.compact())]

    def maybe(self, read):
        return read() if self.u8() else None


class Metadata:
    def __init__(self, raw: bytes):
        b = Bytes(raw)
        if b.take(4) != b"meta" or b.u8() != 14:
            raise ValueError("expected metadata version 14")
        self.types = dict(b.many(lambda: self._type(b)))
        self.storage, self.constants = {}, {}
        b.many(lambda: self._pallet(b))

    def _field(self, b):
        name, kind = b.maybe(b.text), b.compact()
        b.maybe(b.text), b.many(b.text)
        return name, kind

    def _type(self, b):
        key, path = b.compact(), b.many(b.text)
        b.many(lambda: (b.text(), b.maybe(b.compact)))
        form = b.u8()
        if form == 0:
            body = b.many(lambda: self._field(b))
        elif form == 1:
            def variant():
                name, fields, index = b.text(), b.many(lambda: self._field(b)), b.u8()
                b.many(b.text)
                return index, (name, fields)
            body = dict(b.many(variant))
        elif form == 3:
            body = (struct.unpack("<I", b.take(4))[0], b.compact())
        elif form == 4:
            body = b.many(b.compact)
        elif form == 5:
            body = PRIMITIVES[b.u8()]
        elif form == 7:
            body = (b.compact(), b.compact())
        else:
            body = b.compact()
        b.many(b.text)
        return key, (path, form, body)

    def _pallet(self, b):
        pallet = b.text()

        def entry():
            name, optional = b.text(), b.u8() == 0
            hashers, key = [], None
            if b.u8():
                hashers, key = b.many(b.u8), b.compact()
            value, default, docs = b.compact(), b.take(b.compact()), b.many(b.text)
            self.storage[pallet, name] = {"hashers": hashers, "key": key, "value": value, "default": None if optional else default,
                                          "docs": " ".join(docs).strip()}

        def constant():
            name, kind, value = b.text(), b.compact(), b.take(b.compact())
            b.many(b.text)
            self.constants[pallet, name] = (kind, value)

        def items():
            prefix = b.text()
            b.many(entry)
            return prefix

        b.maybe(items)
        b.maybe(b.compact), b.maybe(b.compact), b.many(constant), b.maybe(b.compact), b.u8()

    def decode(self, kind: int, b: Bytes):
        path, form, body = self.types[kind]
        if form == 0:
            if [n for n, _ in body] == [None]:
                return self.decode(body[0][1], b)
            values = [(n, self.decode(k, b)) for n, k in body]
            return dict(values) if all(n for n, _ in values) else [v for _, v in values]
        if form == 1:
            name, fields = body[b.u8()]
            inner = [(n, self.decode(k, b)) for n, k in fields]
            if path[-1:] == ["Option"]:
                return inner[0][1] if inner else None
            return name if not inner else (name, dict(inner) if inner[0][0] else [v for _, v in inner])
        if form in (2, 3):
            n, item = (b.compact(), body) if form == 2 else body
            if self.types[item][1:] == (5, "u8"):
                return "0x" + b.take(n).hex()
            return [self.decode(item, b) for _ in range(n)]
        if form == 4:
            return tuple(self.decode(k, b) for k in body)
        if form == 5:
            if body == "bool":
                return bool(b.u8())
            if body == "str":
                return b.text()
            return int.from_bytes(b.take(int(body[1:]) // 8), "little", signed=body[0] == "i")
        if form == 6:
            return b.compact()
        raise ValueError("bit sequences are not supported")


class Chain:
    def __init__(self, urls: list[str] | None = None, block: int | None = None, meta: Metadata | None = None):
        self.urls, self.session = urls or URLS, requests.Session()
        self.hash = self.ask("chain_getFinalizedHead") if block is None else self.ask("chain_getBlockHash", block)
        self.block = int(self.ask("chain_getHeader", self.hash)["number"], 16) if block is None else block
        self.meta = meta or Metadata(bytes.fromhex(self.ask("state_getMetadata", self.hash)[2:]))

    def ask(self, method: str, *params):
        last = None
        for attempt in range(20):
            try:
                r = self.session.post(self.urls[attempt % len(self.urls)], timeout=60,
                                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": list(params)})
                got = r.json()
                if "result" in got:
                    return got["result"]
                last = got.get("error")
            except (requests.RequestException, ValueError) as error:
                last = error
            time.sleep(60 if "limit" in str(last) or "Too many" in str(last) else 1 + attempt)
        raise RuntimeError(f"{method}: {last}")

    def _prefix(self, pallet: str, item: str) -> str:
        return "0x" + (twox(pallet.encode(), 128) + twox(item.encode(), 128)).hex()

    def value(self, pallet: str, item: str, key: bytes = b""):
        """One stored value. For a map row, `key` is the row's key exactly as stored."""
        entry = self.meta.storage[pallet, item]
        raw = self.ask("state_getStorage", self._prefix(pallet, item) + key.hex(), self.hash)
        data = bytes.fromhex(raw[2:]) if raw else entry["default"]
        return None if data is None else self.meta.decode(entry["value"], Bytes(data))

    def keys(self, prefix: str) -> list[str]:
        out, start = [], None
        while True:
            page = self.ask("state_getKeysPaged", prefix, 1000, start, self.hash)
            out += page
            if len(page) < 1000:
                return out
            start = page[-1]

    def rows(self, items: list[tuple[str, str]], numbers: range) -> list[dict]:
        """The rows of several maps for these subnet numbers, all in one request."""
        want = {}
        for i, (pallet, item) in enumerate(items):
            hashers = self.meta.storage[pallet, item]["hashers"]
            if len(hashers) != 1:
                raise ValueError(f"{item} has more than one key")
            for n in numbers:
                want[self._prefix(pallet, item) + HASHERS[hashers[0]][0](n.to_bytes(2, "little")).hex()] = i, n
        out = [{} for _ in items]
        for key, raw in self.ask("state_queryStorageAt", list(want), self.hash)[0]["changes"]:
            if raw:
                i, n = want[key]
                out[i][n] = self.meta.decode(self.meta.storage[items[i]]["value"], Bytes(bytes.fromhex(raw[2:])))
        return out

    def table(self, pallet: str, item: str) -> dict:
        """Every stored row of a map. Rows still at their default are absent."""
        entry, prefix = self.meta.storage[pallet, item], self._prefix(pallet, item)
        keys = self.keys(prefix)
        kinds = [entry["key"]] if len(entry["hashers"]) == 1 else self.meta.types[entry["key"]][2]
        out = {}
        for a in range(0, len(keys), 500):
            for key, raw in self.ask("state_queryStorageAt", keys[a:a + 500], self.hash)[0]["changes"]:
                b, parts = Bytes(bytes.fromhex(key[2:]), 32), []
                for hasher, kind in zip(entry["hashers"], kinds):
                    _, skip, kept = HASHERS[hasher]
                    b.take(skip)
                    if not kept:
                        raise ValueError(f"{item} hides its keys")
                    parts.append(self.meta.decode(kind, b))
                out[parts[0] if len(parts) == 1 else tuple(parts)] = self.meta.decode(entry["value"], Bytes(bytes.fromhex(raw[2:])))
        return out
