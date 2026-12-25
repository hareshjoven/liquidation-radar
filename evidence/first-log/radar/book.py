from __future__ import annotations

import json
from dataclasses import dataclass, field

import numpy as np


@dataclass
class Book:
    protocol: str
    block: int
    time: int
    users: list[str]
    assets: list[str]
    symbols: list[str]
    price: np.ndarray  # USD, from the protocol's own oracle
    coll: np.ndarray  # token amounts, position x asset
    debt: np.ndarray
    lt: np.ndarray
    params: dict = field(default_factory=dict)

    @property
    def coll_usd(self) -> np.ndarray:
        return self.coll * self.price

    @property
    def debt_usd(self) -> np.ndarray:
        return self.debt * self.price

    @property
    def margin(self) -> np.ndarray:
        # HF = sum(coll*lt*r) / sum(debt*r) with r = price / price now, so HF < 1 exactly when margin @ r < 0.
        return self.coll_usd * self.lt - self.debt_usd

    def health(self) -> np.ndarray:
        with np.errstate(divide="ignore", invalid="ignore"):
            return (self.coll_usd * self.lt).sum(1) / self.debt_usd.sum(1)

    def take(self, rows) -> "Book":
        rows = np.arange(len(self.users))[rows]
        return Book(self.protocol, self.block, self.time, [self.users[i] for i in rows], self.assets, self.symbols,
                    self.price, self.coll[rows], self.debt[rows], self.lt[rows], self.params)

    def save(self, path) -> None:
        out = {"meta": np.array(json.dumps({"protocol": self.protocol, "block": self.block, "time": self.time,
                                            "users": self.users, "assets": self.assets, "symbols": self.symbols,
                                            "params": self.params})), "price": self.price}
        for name in ("coll", "debt", "lt"):
            table = getattr(self, name)
            rows, cols = np.nonzero(table)
            out[name + "_at"] = np.stack([rows, cols]).astype(np.int32)
            out[name] = table[rows, cols]
        np.savez_compressed(path, **out)

    @classmethod
    def load(cls, path) -> "Book":
        with np.load(path) as file:
            meta = json.loads(str(file["meta"]))
            shape = (len(meta["users"]), len(meta["assets"]))
            tables = {}
            for name in ("coll", "debt", "lt"):
                tables[name] = np.zeros(shape)
                tables[name][tuple(file[name + "_at"])] = file[name]
            return cls(price=file["price"], **tables, **meta)
