"""Record real responses for three borrowers at one block: python tests/record_fixture.py"""
import gzip
import json
from pathlib import Path

from radar import aave_v3, comet
from radar.book import Book
from radar.rpc import Rpc

HERE = Path(__file__).parent / "fixtures"
rpc, tape = Rpc(), {}
live = rpc.request
rpc.request = lambda method, params, *a: tape.setdefault(json.dumps([method, params]), live(method, params, *a))

book = Book.load(HERE.parent.parent / "data" / "first.npz")
block = book.block
modes = book.params["emode"]
big = [i for i in range(len(modes)) if book.debt_usd[i].sum() > 50_000]
users = [book.users[next(i for i in big if modes[i] == 0)], book.users[next(i for i in big if modes[i] == 1)],
         book.users[next(i for i in big if (book.coll[i] > 0).sum() >= 3)]]
aave_v3.snapshot(rpc, block, users)
aave_v3.account_data(rpc, block, users)
(HERE / "aave_v3.json.gz").write_bytes(gzip.compress(json.dumps({"block": block, "users": users, "tape": tape}).encode(), mtime=0))
