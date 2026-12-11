"""Replay verification: rebuild venue state from the command log and compare everything.

The log is evidence, so the verifier is strict: versioned header, contiguous record ids, only known
row kinds and operations, exactly one terminal row and it is last, header instrument equal to the
configuration being verified, and the terminal row's ledger AND canonical book state must equal
the replayed ones. A digest is mandatory on the release path (`require_digest=True`).
NOTE: replay uses the production matcher, so it proves determinism and ledger consistency, not
matcher correctness; tests/test_reference_matcher.py checks the matcher against an independent one.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from ..config import Config
from ..sim.book import Book, VenueLedger

SCHEMA = 2
OPS = {"limit", "ioc", "cancel"}


def file_digest(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def replay_log(path: str | Path, cfg: Config, expect_digest: str | None = None, require_digest: bool = False) -> dict:
    inst = cfg.instrument
    book, ledger = Book(inst), VenueLedger(inst)
    expected: list = []
    n_cmd = n_fill = 0
    end_row = None
    errors: list[str] = []
    prev_id = 0
    seen_hdr = False

    def err(msg: str) -> None:
        if len(errors) < 20:
            errors.append(msg)

    def flush(line_no: int) -> None:
        nonlocal expected
        if expected:
            err(f"line {line_no}: {len(expected)} replayed fills missing from log")
            expected = []

    with open(path) as f:
        for raw in f:
            try:
                row = json.loads(raw)
            except json.JSONDecodeError:
                err(f"malformed JSON after record {prev_id}")
                continue
            if not isinstance(row, list) or len(row) < 2 or type(row[0]) is not int:
                err(f"malformed row after record {prev_id}")
                continue
            if row[0] != prev_id + 1:
                err(f"non-contiguous record id {row[0]} after {prev_id}")
            prev_id = row[0]
            kind = row[1]
            if end_row is not None:
                err(f"record {row[0]} follows the terminal row")
                continue
            if kind == "hdr":
                if seen_hdr or row[0] != 1:
                    err("header must be the single first record")
                seen_hdr = True
                h = row[3] if len(row) > 3 and isinstance(row[3], dict) else {}
                if row[2] != SCHEMA:
                    err(f"unsupported schema version {row[2]}")
                for k_ in ("subticks", "price_min", "price_max", "maker_fee_sub", "taker_fee_sub"):
                    if h.get(k_) != getattr(inst, k_):
                        err(f"header {k_}={h.get(k_)} differs from configuration {getattr(inst, k_)}")
            elif not seen_hdr:
                err("log has no header row")
                seen_hdr = True
            elif kind == "cmd":
                flush(row[0])
                if len(row) != 10 or row[3] not in OPS:
                    err(f"record {row[0]}: unknown command {row[3:4]}")
                    continue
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
                    err(f"record {row[0]}: logged fill {got} not reproduced")
            elif kind == "end":
                flush(row[0])
                end_row = row
            else:
                err(f"record {row[0]}: unknown row kind {kind!r}")
    flush(-1)
    if end_row is None:
        err("no terminal row")
    elif len(end_row) != 6:
        err("terminal row has the wrong shape")
    else:
        cash = {int(k): v for k, v in end_row[2].items()}
        inv = {int(k): v for k, v in end_row[3].items()}
        if {k: v for k, v in ledger.cash.items() if v} != {k: v for k, v in cash.items() if v}:
            err("replayed cash differs from logged ledger")
        if {k: v for k, v in ledger.inv.items() if v} != {k: v for k, v in inv.items() if v}:
            err("replayed inventory differs from logged ledger")
        if ledger.fee_account != end_row[4]:
            err("replayed fee account differs")
        if book.state_digest() != end_row[5]:
            err("replayed book state differs from logged book state")
    if not ledger.conserved():
        err("conservation violated (cash + fees != 0 or inventory != 0)")
    digest = file_digest(path)
    if require_digest and not expect_digest:
        err("no expected digest supplied on the release path")
    if expect_digest and digest != expect_digest:
        err("log digest differs from manifest")
    return {"ok": not errors, "errors": errors, "commands": n_cmd, "fills": n_fill, "digest": digest,
            "digest_verified": bool(expect_digest) and digest == expect_digest}
