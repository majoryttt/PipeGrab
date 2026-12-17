import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path


@contextmanager
def database_connection(path: Path) -> Iterator[sqlite3.Connection]:
    """Commit or roll back before releasing the SQLite handle and its page cache."""
    # The connection's own context manager only manages the transaction.
    with closing(sqlite3.connect(path, timeout=5.0)) as conn, conn:
        yield conn
