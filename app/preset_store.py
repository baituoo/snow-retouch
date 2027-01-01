"""Bounded, read-only access to PixCake tables including committed WAL rows.

SQLite immutable=1 alone omits a live write-ahead log. Never let SQLite
open the live log or create files alongside it. A disposable snapshot is used
only when there are committed updates outside the main database.
"""
from contextlib import contextmanager
import json
from pathlib import Path
import sqlite3
import tempfile

LIMIT_DB=96*1024*1024
LIMIT_LOG=64*1024*1024


def _copy(src,dest,limit):
    with src.open("rb") as inp, dest.open("xb") as out:
        total=0
        while True:
            block=inp.read(512*1024)
            if not block:break
            total+=len(block)
            if total>limit:raise ValueError("snapshot exceeds limit")
            out.write(block)


def _stamp(path):
    s=path.stat()
    return s.st_size,s.st_mtime_ns


@contextmanager
def read_database(file):
    file=Path(file).resolve()
    wal=file.with_name(file.name+"-wal")
    conn=None
    temp=None
    try:
        if wal.is_file() and not wal.is_symlink() and wal.resolve()==wal:
            for _ in range(2):
                try:
                    before=_stamp(file),_stamp(wal)
                    if not (0<before[0][0]<=LIMIT_DB and 32<before[1][0]<=LIMIT_LOG):break
                    if temp is None:temp=tempfile.TemporaryDirectory(prefix="snow-read-")
                    shadow=Path(temp.name)/("data"+str(_)+".db")
                    _copy(file,shadow,LIMIT_DB)
                    _copy(wal,shadow.with_name(shadow.name+"-wal"),LIMIT_LOG)
                    if before!=(_stamp(file),_stamp(wal)):continue
                    conn=sqlite3.connect(shadow,timeout=.25)
                    conn.execute("PRAGMA trusted_schema=OFF")
                    conn.execute("PRAGMA query_only=ON")
                    conn.execute("SELECT count(*) FROM sqlite_schema").fetchone()
                    break
                except (OSError,ValueError,sqlite3.Error):
                    if conn:conn.close()
                    conn=None
        if conn is None:
            conn=sqlite3.connect(file.as_uri()+"?mode=ro&immutable=1",uri=True,timeout=.5)
        conn.execute("PRAGMA trusted_schema=OFF")
        conn.execute("PRAGMA query_only=ON")
        yield conn
    finally:
        if conn is not None:conn.close()
        if temp is not None:temp.cleanup()


def metadata():
    with Path(__file__).with_name("preset_catalog.json").open(encoding="utf8") as stream:
        return json.load(stream)

