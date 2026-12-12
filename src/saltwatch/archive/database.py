"""SQLite layout for the two observation feeds and delivery books."""
import json
import sqlite3

from .contracts import Conflict, Feed, encode


SCHEMA = """
CREATE TABLE IF NOT EXISTS probe_observation (
    leg TEXT NOT NULL,
    rowkey TEXT NOT NULL,
    revision INTEGER NOT NULL,
    body TEXT NOT NULL,
    PRIMARY KEY (leg, rowkey, revision)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS reference_observation (
    leg TEXT NOT NULL,
    rowkey TEXT NOT NULL,
    revision INTEGER NOT NULL,
    body TEXT NOT NULL,
    PRIMARY KEY (leg, rowkey, revision)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS edition (
    leg TEXT NOT NULL,
    number INTEGER NOT NULL,
    created TEXT NOT NULL,
    seal TEXT NOT NULL,
    body TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'field',
    round_id TEXT,
    summary TEXT,
    PRIMARY KEY (leg, number)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS collection (
    leg TEXT NOT NULL,
    request_id TEXT NOT NULL,
    number INTEGER NOT NULL,
    selection TEXT NOT NULL,
    body TEXT NOT NULL,
    PRIMARY KEY (leg, request_id),
    FOREIGN KEY (leg, number) REFERENCES edition (leg, number)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS review_round (
    leg TEXT NOT NULL,
    round_id TEXT NOT NULL,
    created TEXT NOT NULL,
    field_edition INTEGER NOT NULL,
    body TEXT NOT NULL,
    edition INTEGER,
    PRIMARY KEY (leg, round_id),
    FOREIGN KEY (leg, field_edition) REFERENCES edition (leg, number),
    FOREIGN KEY (leg, edition) REFERENCES edition (leg, number)
) WITHOUT ROWID;
"""


def _add_missing_columns(conn: sqlite3.Connection) -> None:
    """Keep archives made before review rounds usable in place."""
    columns = {row[1] for row in conn.execute('PRAGMA table_info(edition)')}
    for name, declaration in (
        ('kind', "kind TEXT NOT NULL DEFAULT 'field'"),
        ('round_id', 'round_id TEXT'),
        ('summary', 'summary TEXT'),
    ):
        if name not in columns:
            conn.execute(f'ALTER TABLE edition ADD COLUMN {declaration}')


def install(conn: sqlite3.Connection) -> None:
    conn.execute('PRAGMA journal_mode=WAL')
    conn.executescript(SCHEMA)
    _add_missing_columns(conn)


def write_observations(conn, feed: Feed, leg: str, records) -> tuple[int, int]:
    inserted = 0
    repeated = 0
    table = feed.value
    for rowkey, revision, document in records:
        body = encode(document)
        result = conn.execute(
            f'INSERT OR IGNORE INTO {table} (leg,rowkey,revision,body) VALUES (?,?,?,?)',
            (leg, rowkey, revision, body),
        )
        if result.rowcount:
            inserted += 1
            continue
        prior, = conn.execute(
            f'SELECT body FROM {table} WHERE leg=? AND rowkey=? AND revision=?',
            (leg, rowkey, revision),
        ).fetchone()
        if body != prior:
            raise Conflict(f'conflicting contents at {rowkey} revision {revision}')
        repeated += 1
    return inserted, repeated


def current_observations(conn, feed: Feed, leg: str):
    sql = f'''
        SELECT obs.body FROM {feed.value} AS obs
        JOIN (SELECT rowkey, MAX(revision) AS latest FROM {feed.value} WHERE leg=? GROUP BY rowkey) AS newest
        ON obs.rowkey=newest.rowkey AND obs.revision=newest.latest
        WHERE obs.leg=? ORDER BY obs.rowkey
    '''
    for row in conn.execute(sql, (leg, leg)):
        yield json.loads(row[0])


def revision_history(conn, feed: Feed, leg: str, rowkey: str):
    sql = f'SELECT body FROM {feed.value} WHERE leg=? AND rowkey=? ORDER BY revision'
    return [json.loads(row[0]) for row in conn.execute(sql, (leg, rowkey))]


def survey_counts(conn, leg):
    """Count persisted input revisions and immutable delivery records."""
    rows = conn.execute('''
        SELECT
            (SELECT COUNT(*) FROM probe_observation WHERE leg=:leg) AS probe_revisions,
            (SELECT COUNT(DISTINCT rowkey) FROM probe_observation WHERE leg=:leg) AS probe_slots,
            (SELECT COUNT(*) FROM reference_observation WHERE leg=:leg) AS reference_revisions,
            (SELECT COUNT(DISTINCT rowkey) FROM reference_observation WHERE leg=:leg) AS reference_slots,
            (SELECT COUNT(*) FROM edition WHERE leg=:leg) AS editions,
            (SELECT COUNT(*) FROM collection WHERE leg=:leg) AS receipts
    ''', {'leg': leg}).fetchone()
    return dict(rows)


def newest_revision_ids(conn, feed, leg, prefix):
    return conn.execute(
        f'SELECT rowkey, MAX(revision) AS revision FROM {feed.value} '
        'WHERE leg=? AND rowkey>=? AND rowkey<? GROUP BY rowkey ORDER BY rowkey',
        (leg, prefix, prefix[:-1] + '}'),
    )
