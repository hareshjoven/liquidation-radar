"""Many one-address view calls in one eth_call, by overriding the code of an unused address with a small loop.

State overrides: geth.ethereum.org/docs/interacting-with-geth/rpc/ns-eth (eth_call, third parameter).
"""
from __future__ import annotations

from .rpc import Rpc, RpcError, selector

AT = "0x00000000000000000000000000000000ba7c4ead"


def assemble() -> str:
    # Input: selector padded to 32 bytes, then 40-byte records (target, argument). Output: one word per record.
    # One failed or short reply reverts the batch, so a missing value can never read as zero.
    code, marks, holes = bytearray(), {}, []

    def emit(*parts):
        for part in parts:
            if isinstance(part, str) and part.endswith(":"):
                marks[part[:-1]] = len(code)
                code.append(0x5B)
            elif isinstance(part, str):
                code.extend((0x60, 0))
                holes.append((len(code) - 1, part))
            else:
                code.extend(part if isinstance(part, tuple) else (part,))

    def push(n):
        return (0x60, n)

    zero, load, store, shr = 0x5F, 0x35, 0x52, 0x1C
    emit(zero, load, zero, store, push(32), push(64), "loop:")
    emit(0x81, 0x36, 0x11, 0x15, "end", 0x57)
    emit(0x81, push(20), 0x01, load, push(96), shr, push(4), store)
    emit(push(32), 0x81, push(36), zero, 0x85, load, push(96), shr, 0x5A, 0xFA)
    emit(0x3D, push(31), 0x10, 0x16, 0x15, "fail", 0x57)
    emit(push(32), 0x01, 0x90, push(40), 0x01, 0x90, "loop", 0x56)
    emit("end:", push(64), 0x90, 0x03, push(64), 0xF3, "fail:", zero, zero, 0xFD)
    for at, name in holes:
        code[at] = marks[name]
    return "0x" + code.hex()


CODE = assemble()


def words(rpc: Rpc, signature: str, records: list[tuple[str, str]], block: int, size: int = 3_000) -> list[int]:
    head = selector(signature).ljust(32, b"\0")

    def run(chunk) -> list[int]:
        data = head + b"".join(bytes.fromhex(t[2:]) + bytes.fromhex(a[2:]) for t, a in chunk)
        try:
            reply = bytes.fromhex(rpc.request("eth_call", [{"to": AT, "data": "0x" + data.hex(), "gas": hex(50_000_000)},
                                                           hex(block), {AT: {"code": CODE}}])[2:])
        except RpcError:
            if len(chunk) <= 50:
                raise
            half = len(chunk) // 2
            return run(chunk[:half]) + run(chunk[half:])
        if len(reply) != 32 * len(chunk):
            raise RpcError("bulk read returned a different number of words")
        return [int.from_bytes(reply[i : i + 32], "big") for i in range(0, len(reply), 32)]

    chunks = [records[i : i + size] for i in range(0, len(records), size)]
    return [x for part in rpc.map(run, chunks) for x in part]
