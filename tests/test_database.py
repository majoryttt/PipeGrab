import sqlite3
from pathlib import Path

import pytest

from bot.services.database import database_connection


def test_transaction_closes_on_success_and_failure(tmp_path: Path):
    path = tmp_path / "test.db"
    with database_connection(path) as first:
        first.execute("CREATE TABLE sample (id INTEGER PRIMARY KEY)")
        first.execute("INSERT INTO sample VALUES (1)")
    with pytest.raises(sqlite3.ProgrammingError, match="closed"):
        first.execute("SELECT 1")

    with pytest.raises(sqlite3.IntegrityError), database_connection(path) as second:
        second.execute("INSERT INTO sample VALUES (2)")
        second.execute("INSERT INTO sample VALUES (1)")
    with pytest.raises(sqlite3.ProgrammingError, match="closed"):
        second.execute("SELECT 1")

    with database_connection(path) as third:
        assert third.execute("SELECT id FROM sample").fetchall() == [(1,)]
