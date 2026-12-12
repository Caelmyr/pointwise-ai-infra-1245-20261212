from concurrent.futures import ThreadPoolExecutor

from saltwatch.archive.service import Archive, BadInput, Conflict, Missing
from saltwatch.delivery.service import Delivery
from saltwatch.ingest.service import ProbeBook

from support import Workstation


class TestDelivery(Workstation):
    def setUp(self):
        super().setUp()
        self.books = ProbeBook(self.archive)
        self.desk = Delivery(self.archive)

    def test_incomplete_or_missing_leg_cannot_publish(self):
        with self.assertRaises(Missing):
            self.desk.publish('cape')
        self.books.record('cape', self.probes()[1:])
        with self.assertRaises(Conflict):
            self.desk.publish('cape')
        self.assertEqual(self.desk.editions('cape')['editions'], [])

    def test_identical_publish_reuses_edition_after_reopen(self):
        self.books.record('cape', self.probes())
        first = self.desk.publish('cape')
        second = Delivery(Archive(self.path)).publish('cape')
        self.assertEqual(first | {'reused': True}, second)
        self.assertEqual(self.archive.tally('cape')['editions'], 1)

    def test_historical_scope_unchanged_after_republication(self):
        rows = self.probes()
        self.books.record('cape', rows)
        first = self.desk.publish('cape')
        original = self.desk.collect('cape', first['edition'], 'sill-team', ['sill'])
        self.assertNotIn('basin', original['profiles'])
        newer = [row | {'revision': 2, 'milli': row['milli'] - 100}
                 for row in rows if row['window'] == 'sill']
        self.books.record('cape', newer)
        second = self.desk.publish('cape')
        reopened = Delivery(Archive(self.path))
        self.assertEqual(reopened.receipt('cape', 'sill-team'), original)
        self.assertEqual(reopened.collect('cape', 1, 'sill-team', ['sill']), original)
        with self.assertRaises(Conflict):
            reopened.collect('cape', 1, 'late-team', ['sill'])
        both = reopened.collect('cape', second['edition'], 'both-windows')
        self.assertEqual(both['profiles']['sill'][0]['shallow_milli'], 34100)
        self.assertEqual(reopened.adoption('cape')['adoptions_by_window'], {'basin': 1, 'sill': 2})

    def test_retry_checks_edition_and_canonical_scope(self):
        self.books.record('cape', self.probes())
        self.desk.publish('cape')
        claimed = self.desk.collect('cape', 1, 'out', ['sill', 'basin'])
        self.assertEqual(self.desk.collect('cape', 1, 'out', ['basin', 'sill']), claimed)
        with self.assertRaises(Conflict):
            self.desk.collect('cape', 1, 'out')
        with self.assertRaises(Conflict):
            self.desk.collect('cape', 1, 'out', ['sill'])
        self.assertEqual(self.desk.adoption('cape', 1)['receipts'][0]['whole_leg_requested'], False)

    def test_out_of_scope_or_duplicate_selection_creates_no_receipt(self):
        self.books.record('cape', self.probes())
        self.desk.publish('cape')
        with self.assertRaises(Conflict):
            self.desk.collect('cape', 1, 'outside', ['sill', 'shelf'])
        with self.assertRaises(BadInput):
            self.desk.collect('cape', 1, 'duplicate', ['sill', 'sill'])
        with self.assertRaises(Missing):
            self.desk.receipt('cape', 'outside')
        self.assertEqual(self.archive.tally('cape')['receipts'], 0)

    def test_concurrent_repeat_only_creates_one_receipt(self):
        self.books.record('cape', self.probes())
        self.desk.publish('cape')
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: self.desk.collect('cape', 1, 'buoy-team', ['sill']), range(8)))
        self.assertTrue(all(result == results[0] for result in results))
        self.assertEqual(self.archive.tally('cape')['receipts'], 1)

    def test_corrupt_snapshot_seal_fails_before_pickup(self):
        self.books.record('cape', self.probes())
        self.desk.publish('cape')
        with self.archive.write() as conn:
            conn.execute("UPDATE edition SET body='{}' WHERE leg='cape'")
        with self.assertRaises(Conflict):
            self.desk.collect('cape', 1, 'tampered')
        self.assertEqual(self.archive.tally('cape')['receipts'], 0)

    def test_verify_portable_receipt_compares_recorded_bytes_and_scope(self):
        self.books.record('cape', self.probes())
        self.desk.publish('cape')
        original = self.desk.collect('cape', 1, 'portable', ['sill'])
        reordered = dict(reversed(list(original.items())))
        self.assertTrue(self.desk.verify('cape', 'portable', reordered)['match'])
        changed = dict(original, windows=['basin', 'sill'], claim='unverified')
        changed.pop('seal')
        verdict = self.desk.verify('cape', 'portable', changed)
        self.assertFalse(verdict['match'])
        self.assertEqual(verdict['changed'], ['windows'])
        self.assertEqual(verdict['missing'], ['seal'])
        self.assertEqual(verdict['extra'], ['claim'])
        self.assertEqual(self.desk.receipt('cape', 'portable'), original)

    def test_same_request_identifier_is_isolated_between_survey_legs(self):
        rows = self.probes()
        self.books.record('cape', rows)
        self.books.record('outer', [row | {'milli': row['milli'] - 200} for row in rows])
        for leg in ('cape', 'outer'):
            self.desk.publish(leg)
            self.desk.collect(leg, 1, 'ship', ['sill'])
        cape = self.desk.receipt('cape', 'ship')
        outer = self.desk.receipt('outer', 'ship')
        self.assertEqual(cape['profiles']['sill'][0]['shallow_milli'], 34200)
        self.assertEqual(outer['profiles']['sill'][0]['shallow_milli'], 34000)
        self.assertNotEqual(cape['seal'], outer['seal'])

    def test_nonidentical_competing_scopes_have_only_one_winner(self):
        self.books.record('cape', self.probes())
        self.desk.publish('cape')

        def collect(window):
            try:
                return self.desk.collect('cape', 1, 'shared-key', [window])
            except Conflict:
                return None

        with ThreadPoolExecutor(max_workers=2) as pool:
            result = [item for item in pool.map(collect, ('basin', 'sill')) if item is not None]
        self.assertEqual(len(result), 1)
        self.assertEqual(self.desk.receipt('cape', 'shared-key'), result[0])
        self.assertEqual(self.archive.tally('cape')['receipts'], 1)

    def test_unpublished_revisions_leave_current_sealed_export_intact(self):
        rows = self.probes()
        self.books.record('cape', rows)
        original = self.desk.publish('cape')
        updates = [row | {'revision': 2, 'milli': row['milli'] - 100} for row in rows]
        self.books.record('cape', updates)
        pickup = self.desk.collect('cape', 1, 'on-watch')
        self.assertEqual(pickup['seal'], original['seal'])
        self.assertEqual(pickup['profiles']['sill'][0]['shallow_milli'], 34200)
        self.assertEqual(self.desk.editions('cape')['editions'][0]['edition'], 1)
