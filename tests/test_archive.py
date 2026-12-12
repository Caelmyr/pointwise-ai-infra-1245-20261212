import sqlite3
from threading import Event, Thread

from saltwatch.archive.service import (Archive, BadInput, Conflict, Feed, current_observations, decode_document,
                                      revision_history, write_observations)

from support import Workstation


class TestArchive(Workstation):
    def test_rollback_of_conflicting_feed_write(self):
        record = ('cast-1', 1, {'milli': 34000})
        with self.archive.write() as conn:
            self.assertEqual(write_observations(conn, Feed.PROBES, 'cape', [record]), (1, 0))
        with self.assertRaises(Conflict):
            with self.archive.write() as conn:
                write_observations(conn, Feed.PROBES, 'cape', [
                    ('cast-2', 1, {'milli': 34200}), ('cast-1', 1, {'milli': 34200}),
                ])
        with Archive(self.path).read() as conn:
            self.assertEqual(list(current_observations(conn, Feed.PROBES, 'cape')), [{'milli': 34000}])

    def test_current_returns_max_revision_in_each_leg_and_feed(self):
        with self.archive.write() as conn:
            for feed, leg, revision in (
                (Feed.PROBES, 'cape', 4), (Feed.PROBES, 'cape', 2),
                (Feed.PROBES, 'bank', 7), (Feed.REFERENCES, 'cape', 3),
            ):
                write_observations(conn, feed, leg, [('slot', revision, {'r': revision})])
        with self.archive.read() as conn:
            self.assertEqual(list(current_observations(conn, Feed.PROBES, 'cape')), [{'r': 4}])
            self.assertEqual(list(current_observations(conn, Feed.REFERENCES, 'cape')), [{'r': 3}])
            self.assertEqual(revision_history(conn, Feed.PROBES, 'cape', 'slot'), [{'r': 2}, {'r': 4}])

    def test_snapshot_stays_consistent_during_later_commit(self):
        finished = Event()
        failures = []

        def commit():
            try:
                with self.archive.write() as conn:
                    write_observations(conn, Feed.PROBES, 'cape', [('key', 2, {'r': 2})])
            except Exception as exc:
                failures.append(exc)
            finally:
                finished.set()

        with self.archive.write() as conn:
            write_observations(conn, Feed.PROBES, 'cape', [('key', 1, {'r': 1})])
        with self.archive.read() as reader:
            self.assertEqual(list(current_observations(reader, Feed.PROBES, 'cape')), [{'r': 1}])
            thread = Thread(target=commit)
            thread.start()
            self.assertTrue(finished.wait(2))
            thread.join()
            self.assertEqual(failures, [])
            self.assertEqual(list(current_observations(reader, Feed.PROBES, 'cape')), [{'r': 1}])
        with self.archive.read() as reader:
            self.assertEqual(list(current_observations(reader, Feed.PROBES, 'cape')), [{'r': 2}])

    def test_foreign_key_prevents_orphan_collection(self):
        with self.assertRaises(sqlite3.IntegrityError):
            with self.archive.write() as conn:
                conn.execute("INSERT INTO collection VALUES ('cape','r',1,'null','{}')")
        self.assertEqual(self.archive.tally('cape')['receipts'], 0)

    def test_archive_counts_slots_and_unique_revisions(self):
        with self.archive.write() as conn:
            measured = ('slot', 1, {'r': 1})
            write_observations(conn, Feed.PROBES, 'cape', [measured, measured, ('slot', 2, {'r': 2})])
            write_observations(conn, Feed.REFERENCES, 'other', [('slot', 1, {'r': 1})])
        counts = self.archive.tally('cape')
        self.assertEqual((counts['probe_revisions'], counts['probe_slots'], counts['reference_slots']), (2, 1, 0))
        self.assertEqual(self.archive.legs(), ['cape'])

    def test_document_rejects_nonfinite_and_duplicate_keys(self):
        for text in ('{"milli":NaN}', '{"milli":1e999}', '{"milli":1,"milli":2}', '[1,]'):
            with self.subTest(text=text), self.assertRaises(BadInput):
                decode_document(text)
        self.assertEqual(decode_document('[{"milli":34000}]'), [{'milli': 34000}])

    def test_empty_projection_and_reopening_preserve_schema(self):
        original = self.archive.tally('empty')
        self.assertEqual(set(original) - {'leg'}, {'probe_revisions', 'probe_slots', 'reference_revisions',
                                                    'reference_slots', 'editions', 'receipts'})
        self.assertEqual(set(original.values()) - {'empty'}, {0})
        with self.archive.write() as conn:
            mode = conn.execute('PRAGMA journal_mode').fetchone()[0]
            self.assertEqual(mode, 'wal')
            write_observations(conn, Feed.REFERENCES, 'empty', [('a', 1, {'v': 3})])
        reopened = Archive(self.path)
        self.assertEqual(reopened.tally('empty')['reference_revisions'], 1)
        self.assertEqual(reopened.legs(), [])
