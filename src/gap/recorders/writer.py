"""Append-only gzip JSONL files: one line per message, exactly as received,
with our own receive time in milliseconds."""

from __future__ import annotations

import gzip
import json
from datetime import date
from pathlib import Path
from typing import Iterator

from ..config import DATA_DIR
from ..timeutil import now_ms


def raw_path(venue: str, day: date, stream: str, root: Path | None = None) -> Path:
    root = Path(root) if root is not None else DATA_DIR / "raw"
    return root / venue / day.isoformat() / f"{stream}.jsonl.gz"


class JsonlWriter:
    """Each reopen appends a new gzip member, so a restarted recorder
    never overwrites what it already saved."""

    def __init__(self, path: Path, flush_every: int = 500):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._f = gzip.open(self.path, "at", encoding="utf-8")
        self._n = 0
        self._flush_every = flush_every

    def write(self, msg: dict, recv_ms: int | None = None) -> None:
        line = json.dumps({"recv_ms": recv_ms if recv_ms is not None else now_ms(), "msg": msg},
                          separators=(",", ":"))
        self._f.write(line + "\n")
        self._n += 1
        if self._n % self._flush_every == 0:
            self._f.flush()

    @property
    def count(self) -> int:
        return self._n

    def close(self) -> None:
        self._f.close()

    def __enter__(self) -> "JsonlWriter":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


def read_jsonl(path: Path) -> Iterator[dict]:
    """Yield {'recv_ms': ..., 'msg': ...} records. Skips a torn last line and
    stops cleanly if the file was cut off mid-write (recorder killed)."""
    with gzip.open(path, "rt", encoding="utf-8") as f:
        try:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    yield json.loads(line)
                except json.JSONDecodeError:
                    continue
        except EOFError:
            return
