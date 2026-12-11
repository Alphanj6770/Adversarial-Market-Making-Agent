"""Replay verification: rebuild venue state from the command log and compare everything."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from ..config import Config
from ..sim.book import Book, VenueLedger


def file_digest(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def replay_log(path: str | Path, cfg: Config, expect_digest: str | None = None) -> dict:
    inst = cfg.instrument
    book, ledger = Book(inst), VenueLedger(inst)
    expected: list = []
    n_cmd = n_fill = 0
    end_row = None
    errors: list[str] = []

    def flush(line_no: int) -> None:
        nonlocal expected
        if expected:
            errors.append(f"line {line_no}: {len(expected)} replayed fills missing from log")
            expected = []

    with open(path) as f:
        for raw in f:
            row = json.loads(raw)
            kind = row[1]
            if kind == "cmd":
                flush(row[0])
                _, _, ts, op, owner, cid, side, price, qty, flag = row
                n_cmd += 1
                if op == "limit":
                    _, _, fills = book.limit(owner, cid, side, price, qty, bool(flag))
                elif op == "ioc":
                    _, _, fills = book.ioc(owner, cid, side, qty, None if price < 0 else price)
                else:
                    book.cancel(owner, cid)
                    fills = []
                for fl in fills:
                    ledger.apply(fl)
                    expected.append([fl.fill_id, fl.price, fl.qty, fl.maker.owner, fl.maker.cid,
                                     fl.taker_owner, fl.taker_cid, fl.taker_side])
            elif kind == "fill":
                n_fill += 1
                got = row[3:]
                if not expected or expected.pop(0) != got:
                    errors.append(f"line {row[0]}: logged fill {got} not reproduced")
            elif kind == "end":
                flush(row[0])
                end_row = row
    flush(-1)
    if end_row is not None:
        cash = {int(k): v for k, v in end_row[2].items()}
        inv = {int(k): v for k, v in end_row[3].items()}
        if {k: v for k, v in ledger.cash.items() if v} != {k: v for k, v in cash.items() if v}:
            errors.append("replayed cash differs from logged ledger")
        if {k: v for k, v in ledger.inv.items() if v} != {k: v for k, v in inv.items() if v}:
            errors.append("replayed inventory differs from logged ledger")
        if ledger.fee_account != end_row[4]:
            errors.append("replayed fee account differs")
    else:
        errors.append("no end row")
    if not ledger.conserved():
        errors.append("conservation violated (cash + fees != 0 or inventory != 0)")
    digest = file_digest(path)
    if expect_digest and digest != expect_digest:
        errors.append("log digest differs from manifest")
    return {"ok": not errors, "errors": errors, "commands": n_cmd, "fills": n_fill, "digest": digest}
