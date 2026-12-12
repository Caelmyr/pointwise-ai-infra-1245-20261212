from saltwatch.archive.service import BadInput, Conflict, Missing
from saltwatch.delivery.service import Delivery
from saltwatch.ingest.service import ProbeBook
from saltwatch.references.service import ReferenceShelf
from saltwatch.reviews.service import Corrections

from support import Workstation


def reference(window, cast, band, milli, sample=None, **changes):
    return dict(window=window, cast=cast, band=band, source='shore',
                sample=sample or f'{window}-{cast}-{band}', milli=milli,
                quality='ok', revision=1) | changes


FIRST = [
    reference('sill', 1, 'shallow', 34000), reference('sill', 1, 'deep', 34600),
    reference('sill', 2, 'shallow', 34000), reference('sill', 2, 'deep', 34600),
    reference('basin', 1, 'shallow', 33900), reference('basin', 1, 'deep', 33930),
]
REST = [
    reference('basin', 2, 'shallow', 33900), reference('basin', 2, 'deep', 33930),
]


def without_offset():
    return [reference('sill', cast, band, 34200 if band == 'shallow' else 34800)
            for cast in (1, 2) for band in ('shallow', 'deep')] + \
           [reference('basin', 1, 'shallow', 33900), reference('basin', 1, 'deep', 33930)]


def conflicting():
    return [reference('sill', cast, band, 34000)
            for cast in (1, 2) for band in ('shallow', 'deep')] + \
           [reference('basin', 1, 'shallow', 33900), reference('basin', 1, 'deep', 33930)]


class TestReview(Workstation):
    def setUp(self):
        super().setUp()
        self.books = ProbeBook(self.archive)
        self.shelf = ReferenceShelf(self.archive)
        self.delivery = Delivery(self.archive)
        self.reviews = Corrections(self.archive)
        self.books.record('cape', self.probes())
        self.delivery.publish('cape')

    def windows(self, report):
        return {window['window']: window for window in report['windows']}

    def test_first_batch_proves_offset_thermocline_and_leaves_half_sampled_window_pending(self):
        self.shelf.intake('cape', FIRST)
        report = self.reviews.review('cape', 'r1')
        windows = self.windows(report)
        self.assertEqual(windows['sill']['state'], 'proven_offset')
        self.assertEqual(windows['sill']['offset_milli'], 200)
        self.assertEqual(windows['sill']['evidence_interval_milli'], {'low': 180, 'high': 220})
        self.assertTrue(windows['sill']['thermocline'])
        self.assertEqual(windows['basin']['state'], 'pending')
        self.assertIsNone(windows['basin']['offset_milli'])
        self.assertEqual(report['offsets'], {'basin': 0, 'sill': 200})
        self.assertEqual(report['adoptable_windows'], ['sill'])
        self.assertEqual(report['pending_windows'], ['basin'])
        self.assertEqual(len(windows['sill']['gaps_milli']), 8)
        self.assertEqual(len(windows['basin']['gaps_milli']), 4)

    def test_identical_probes_and_same_gradient_can_prove_no_offset(self):
        self.shelf.intake('cape', without_offset())
        windows = self.windows(self.reviews.review('cape', 'r1'))
        self.assertEqual(windows['sill']['state'], 'proven_no_offset')
        self.assertEqual(windows['sill']['offset_milli'], 0)
        self.assertEqual(windows['sill']['correction'], None)
        self.assertTrue(windows['sill']['thermocline'])
        self.assertEqual(windows['basin']['state'], 'pending')

    def test_conflicting_pairs_cannot_share_one_offset(self):
        self.shelf.intake('cape', conflicting())
        report = self.reviews.review('cape', 'r1')
        windows = self.windows(report)
        self.assertEqual(windows['sill']['state'], 'pending')
        self.assertIsNone(windows['sill']['offset_milli'])
        self.assertNotIn('sill', report['adoptable_windows'])
        with self.assertRaises(Conflict):
            self.reviews.adjudicate('cape', 'r1', ['sill'])

    def test_reused_bottle_cannot_witness_any_location(self):
        rows = [row | {'sample': 'sill-shared'} for row in FIRST if row['window'] == 'sill']
        self.shelf.intake('cape', rows)
        windows = self.windows(self.reviews.review('cape', 'r1'))
        self.assertEqual(windows['sill']['state'], 'pending')
        self.assertEqual(windows['sill']['complete_casts'], [])
        self.assertEqual(windows['sill']['gaps_milli'], [])

    def test_reused_bottle_only_disqualifies_its_own_locations(self):
        rows = [row | {'sample': ('basin-1-deep' if row['sample'] == 'basin-1-shallow' else row['sample'])}
                for row in FIRST] + REST
        self.shelf.intake('cape', rows)
        windows = self.windows(self.reviews.review('cape', 'r1'))
        self.assertEqual(windows['sill']['state'], 'proven_offset')
        self.assertEqual(windows['basin']['state'], 'pending')

    def test_deck_other_window_cast_and_depth_never_fill_a_gap(self):
        rows = [row for row in FIRST if not (row['window'] == 'sill' and row['cast'] == 2)]
        self.shelf.intake('cape', rows)
        self.shelf.intake('cape', [
            reference('sill', 2, 'shallow', 34000, sample='deck-shallow', source='deck'),
            reference('sill', 9, 'shallow', 34000),
            reference('basin', 2, 'deep', 34600),
        ])
        windows = self.windows(self.reviews.review('cape', 'r1'))
        self.assertEqual(windows['sill']['state'], 'pending')
        self.assertEqual(windows['sill']['complete_casts'], [1])

    def test_window_needs_two_casts_and_no_unsampled_cast(self):
        self.books.record('cape', [row | {'cast': 3} for row in self.probes() if row['window'] == 'sill'])
        self.shelf.intake('cape', FIRST + REST)
        windows = self.windows(self.reviews.review('cape', 'r1'))
        self.assertEqual(windows['sill']['state'], 'pending')
        self.assertEqual(windows['sill']['reason'], 'incomplete cast evidence')

    def test_superseded_and_masked_shore_rows_are_not_evidence(self):
        self.shelf.intake('cape', FIRST)
        self.shelf.intake('cape', [
            reference('sill', 1, 'deep', None, quality='masked', revision=2),
            reference('sill', 2, 'shallow', 34000, quality='suspect', revision=2),
        ])
        windows = self.windows(self.reviews.review('cape', 'r1'))
        self.assertEqual(windows['sill']['state'], 'pending')
        self.assertEqual(windows['sill']['complete_casts'], [])

    def test_duplicate_resend_reordering_and_batching_do_not_change_conclusion(self):
        self.shelf.intake('cape', FIRST)
        first = self.reviews.review('cape', 'r1')
        self.shelf.intake('cape', REST)
        complete = self.reviews.review('cape', 'r1')
        self.shelf.intake('cape', list(reversed(FIRST + REST)))
        self.shelf.intake('cape', FIRST + REST)
        again = self.reviews.review('cape', 'r1')
        self.assertEqual(again['windows'], complete['windows'])
        self.assertEqual(self.windows(complete)['basin']['state'], 'proven_no_offset')
        self.assertEqual(self.windows(first)['basin']['state'], 'pending')

    def test_late_reference_only_completes_originally_pending_windows(self):
        self.shelf.intake('cape', FIRST)
        self.reviews.review('cape', 'r1')
        self.shelf.intake('cape', REST)
        report = self.reviews.review('cape', 'r1')
        self.assertEqual(report['pending_windows'], [])
        self.assertEqual(report['offsets'], {'basin': 0, 'sill': 200})

    def test_review_requires_a_published_field_edition(self):
        with self.assertRaises(Missing):
            Corrections(self.archive).review('legacy', 'r1')
        self.reviews.review('cape', 'r1')
        with self.assertRaises(Conflict):
            self.reviews.review('cape', 'r2')

    def test_only_one_review_round_per_leg(self):
        self.reviews.review('cape', 'r1')
        with self.assertRaises(Conflict):
            self.reviews.review('cape', 'r2')
        self.assertEqual(self.reviews.status('cape')['correction'], None)
