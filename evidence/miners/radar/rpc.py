from __future__ import annotations

import itertools
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests
from eth_abi import decode, encode
from eth_utils import keccak

ROOT = Path(os.environ.get("RADAR_ROOT", Path(__file__).resolve().parent.parent))
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"


class RpcError(RuntimeError):
    pass


def selector(signature: str) -> bytes:
    return keccak(text=signature)[:4]


def topic(signature: str) -> str:
    return "0x" + keccak(text=signature).hex()


def call_data(signature: str, *args) -> bytes:
    types = signature[signature.index("(") + 1 : -1]
    return selector(signature) + (encode(types.split(","), args) if types else b"")


def endpoints(name: str) -> list[str]:
    value = os.environ.get(name, "")
    env = ROOT / ".env"
    if not value and env.exists():
        for line in env.read_text().splitlines():
            if line.startswith(name + "="):
                value = line.split("=", 1)[1]
    urls = [u.strip() for u in value.split(",") if u.strip()]
    if not urls:
        raise RpcError(f"set {name} (see .env.example)")
    return urls


class Rpc:
    def __init__(self, state=None, logs=None, workers: int = 6, timeout: float = 8, attempts: int = 9):
        self.state_urls = state or endpoints("RADAR_STATE_URLS")
        self.logs_urls = [(u, int(n)) for u, n in (e.rsplit("|", 1) for e in logs or endpoints("RADAR_LOGS_URLS"))]
        self.workers, self.timeout, self.attempts = workers, timeout, attempts
        self._session = requests.Session()
        self._session.mount("https://", requests.adapters.HTTPAdapter(pool_connections=8, pool_maxsize=32))
        self._turn = itertools.count()

    def _post(self, url, body, timeout):
        return self._session.post(url, json=body, timeout=timeout)

    def request(self, method: str, params: list, urls: list[str] | None = None, attempts: int | None = None):
        urls = urls or self.state_urls
        first = next(self._turn)
        last = "no attempt"
        for attempt in range(attempts or self.attempts):
            lap = attempt // len(urls)
            if attempt and attempt % len(urls) == 0:
                time.sleep(min(8, 0.3 * 2**lap))
            try:
                body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
                response = self._post(urls[(first + attempt) % len(urls)], body, self.timeout * (1 + lap))
                if response.status_code == 200:
                    reply = response.json()
                    if reply.get("result") is not None:
                        return reply["result"]
                    last = str(reply.get("error", "null result"))
                    if "revert" in last:
                        break
                else:
                    last = f"HTTP {response.status_code}"
            except (requests.RequestException, ValueError) as error:
                last = type(error).__name__
        raise RpcError(f"{method}: {last}")

    def block_number(self) -> int:
        return int(self.request("eth_blockNumber", []), 16)

    def timestamp(self, block: int) -> int:
        return int(self.request("eth_getBlockByNumber", [hex(block), False])["timestamp"], 16)

    def call(self, to: str, data: bytes, block: int | str = "latest") -> bytes:
        tag = hex(block) if isinstance(block, int) else block
        return bytes.fromhex(self.request("eth_call", [{"to": to, "data": "0x" + data.hex()}, tag])[2:])

    def logs(self, address, topics: list, start: int, end: int) -> list[dict]:
        first = next(self._turn)
        error = None
        for attempt in range(3 * len(self.logs_urls)):
            url, span = self.logs_urls[(first + attempt) % len(self.logs_urls)]
            found = []
            try:
                for low in range(start, end + 1, span):
                    query = {"address": address, "topics": topics, "fromBlock": hex(low),
                             "toBlock": hex(min(low + span - 1, end))}
                    found += self.request("eth_getLogs", [query], [url], 3)
                return found
            except RpcError as failed:
                error = failed
        raise RpcError(f"logs {start}-{end}: {error}")

    def map(self, fn, items) -> list:
        with ThreadPoolExecutor(self.workers) as pool:
            return list(pool.map(fn, items))

    def multicall(self, calls: list[tuple[str, bytes]], block: int | str = "latest", size: int = 400) -> list[bytes | None]:
        def run(chunk):
            data = selector("aggregate3((address,bool,bytes)[])") + encode(
                ["(address,bool,bytes)[]"], [[(to, True, data) for to, data in chunk]]
            )
            try:
                (rows,) = decode(["(bool,bytes)[]"], self.call(MULTICALL3, data, block))
            except RpcError:
                if len(chunk) == 1:
                    raise
                half = len(chunk) // 2
                return run(chunk[:half]) + run(chunk[half:])
            if len(rows) != len(chunk):
                raise RpcError("multicall returned a different number of rows")
            return [value if ok else None for ok, value in rows]

        chunks = [calls[i : i + size] for i in range(0, len(calls), size)]
        return [row for part in self.map(run, chunks) for row in part]

    def words(self, signature: str, records: list[tuple[str, str]], block: int | str = "latest") -> list[int]:
        """First return word of a one-address view for each (contract, argument)."""
        replies = self.multicall([(to, call_data(signature, a)) for to, a in records], block, 500)
        if any(r is None or len(r) < 32 for r in replies):
            raise ValueError("view call reverted")
        return [int.from_bytes(r[:32], "big") for r in replies]
