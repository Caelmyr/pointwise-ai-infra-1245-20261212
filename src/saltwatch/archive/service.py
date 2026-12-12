"""Connection lifecycle and transaction boundaries for a local station."""
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from .contracts import BadInput, Conflict, Feed, Missing, decode_document, encode, integer, member, token
from .database import (current_observations, install, newest_revision_ids, revision_history,
                       survey_counts, write_observations)


class Archive:
    def __init__(self, path):
        self.path = Path(path)
        with self.connection() as conn:
            install(conn)

    @contextmanager
    def connection(self):
        conn = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute('PRAGMA foreign_keys=ON')
            yield conn
        finally:
            conn.close()

    @contextmanager
    def read(self):
        with self._transaction('BEGIN') as conn:
            yield conn

    @contextmanager
    def write(self):
        with self._transaction('BEGIN IMMEDIATE') as conn:
            yield conn

    @contextmanager
    def _transaction(self, statement):
        with self.connection() as conn:
            conn.execute(statement)
            try:
                yield conn
            except BaseException:
                conn.rollback()
                raise
            else:
                conn.commit()

    def legs(self) -> list[str]:
        with self.read() as conn:
            return [row[0] for row in conn.execute('SELECT DISTINCT leg FROM probe_observation ORDER BY leg')]

    def tally(self, leg):
        leg = token(leg, 'leg')
        with self.read() as conn:
            return {'leg': leg, **survey_counts(conn, leg)}
