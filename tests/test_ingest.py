from saltwatch.archive.service import BadInput, Conflict, Missing
from saltwatch.ingest.service import ProbeBook

from support import Workstation


class TestIngest(Workstation):
    def setUp(self):
        super().setUp()
        self.book = ProbeBook(self.archive)

    def test_masked_latest_revision_excludes_only_its_band(self):
        rows = self.probes()
        self.book.record('cape', rows + [rows[0] | {'revision': 2, 'milli': None, 'quality': 'masked'}])
        cast = self.book.inspect('cape', 'sill', 1)
        self.assertFalse(cast['ready'])
        self.assertIsNone(cast['bands']['shallow']['central'])
        self.assertEqual(cast['bands']['shallow']['reason'], 'quality')
        self.assertEqual(cast['bands']['deep']['central'], 34800)
        inventory = self.book.inventory('cape')['windows']
        self.assertEqual(inventory[0]['ready'], 2)
        self.assertEqual(inventory[1]['band_flags'], {'quality': 1})

    def test_disagreement_threshold_and_report(self):
        rows = self.probes()
        changed = rows[1]
        rows[1] = changed | {'milli': changed['milli'] + 20}
        self.book.record('cape', rows)
        self.assertEqual(self.book.inspect('cape', 'sill', 1)['bands']['shallow']['central'], 34210)
        self.book.record('cape', [changed | {'milli': changed['milli'] + 21, 'revision': 2}])
        self.assertEqual(self.book.inspect('cape', 'sill', 1)['bands']['shallow']['reason'], 'disagreement')

    def test_missing_probe_never_pairs_across_window_or_depth(self):
        rows = self.probes()
        self.book.record('cape', rows[1:])
        cast = self.book.inspect('cape', 'sill', 1)
        self.assertIsNone(cast['bands']['shallow']['primary'])
        self.assertEqual(cast['bands']['shallow']['reason'], 'missing_probe')
        self.assertTrue(self.book.inspect('cape', 'basin', 1)['ready'])

    def test_identical_resend_after_superseding_preserves_current(self):
        row = self.probes()[0]
        new = row | {'revision': 4, 'milli': 34205}
        self.book.record('cape', [new, row])
        replay = self.book.record('cape', [row, new])
        self.assertEqual((replay['inserted'], replay['repeated']), (0, 2))
        revisions = self.book.history('cape', 'sill', 1, 'shallow', 'primary')
        self.assertEqual([item['revision'] for item in revisions], [1, 4])
        with self.assertRaises(Conflict):
            self.book.record('cape', [row | {'milli': 32000}])
        self.assertEqual(self.book.history('cape', 'sill', 1, 'shallow', 'primary'), revisions)

    def test_invalid_milli_flags_reject_entire_import(self):
        row = self.probes()[0]
        for invalid in (True, 34.2, -1, None, 100000):
            with self.subTest(invalid=invalid), self.assertRaises(BadInput):
                self.book.record('cape', [row, row | {'milli': invalid}])
        self.assertEqual(self.book.inventory('cape')['windows'], [])

    def test_cast_inspection_exposes_labels_and_unknown_cast(self):
        self.book.record('cape', self.probes())
        cast = self.book.inspect('cape', 'sill', 1)
        self.assertEqual({row['probe'] for row in cast['readings']}, {'primary', 'twin'})
        self.assertEqual({row['received'] for row in cast['readings']}, {1})
        with self.assertRaises(Missing):
            self.book.inspect('cape', 'sill', 12)

    def test_band_history_does_not_follow_prefix_into_other_cast_or_window(self):
        first = self.probes()[0]
        self.book.record('cape', [first, first | {'cast': 10}, first | {'window': 'sill-east'}])
        amended = first | {'revision': 2, 'milli': 34198}
        self.book.record('cape', [amended])
        report = self.book.inspect('cape', 'sill', 1)
        self.assertEqual(len(report['readings']), 1)
        self.assertEqual(report['readings'][0]['revision'], 2)
        self.assertEqual(report['readings'][0]['received'], 2)
        self.assertEqual(self.book.inspect('cape', 'sill-east', 1)['readings'][0]['received'], 1)
        self.assertEqual(self.book.inspect('cape', 'sill', 10)['readings'][0]['milli'], 34200)
