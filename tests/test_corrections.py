from saltwatch.archive.service import Archive, Conflict, Missing
from saltwatch.delivery.service import Delivery
from saltwatch.ingest.service import ProbeBook
from saltwatch.references.service import ReferenceShelf
from saltwatch.reviews.service import Corrections

from support import Workstation
from test_reviews import FIRST, REST, without_offset


class TestCorrection(Workstation):
    def setUp(self):
        super().setUp()
        self.books = ProbeBook(self.archive)
        self.shelf = ReferenceShelf(self.archive)
        self.delivery = Delivery(self.archive)
        self.reviews = Corrections(self.archive)
        self.books.record('cape', self.probes())
        self.field = self.delivery.publish('cape')
        self.field_pickup = self.delivery.collect('cape', 1, 'old-sill', ['sill'])

    def prepare(self, rows=FIRST):
        self.shelf.intake('cape', rows)
        return self.reviews.review('cape', 'r1')

    def test_field_edition_serves_history_but_no_new_requests_once_review_begins(self):
        self.prepare()
        with self.assertRaises(Conflict):
            self.delivery.collect('cape', 1, 'late-field', ['sill'])
        self.assertEqual(self.delivery.receipt('cape', 'old-sill'), self.field_pickup)
        self.assertEqual(self.archive.tally('cape')['receipts'], 1)

    def test_early_spend_seals_one_window_and_ends_the_leg_delivery(self):
        self.prepare()
        sealed = self.reviews.adjudicate('cape', 'r1', ['sill'])
        self.assertEqual(sealed['edition'], 2)
        self.assertEqual(sealed['windows'], ['sill'])
        self.assertEqual(sealed['summary']['offsets'], {'sill': 200})
        self.assertEqual(len(sealed['summary']['windows']), 1)
        pickup = self.delivery.collect('cape', 2, 'sill-team', ['sill'])
        self.assertEqual(pickup['windows'], ['sill'])
        corrected = pickup['profiles']['sill']
        self.assertEqual([(point['shallow_milli'], point['deep_milli']) for point in corrected],
                         [(34000, 34600), (34000, 34600)])
        self.assertEqual([point['gradient_milli'] for point in corrected], [600, 600])
        self.assertEqual([point['field_shallow_milli'] for point in corrected], [34200, 34200])
        self.assertEqual(pickup['profiles']['sill'][0]['probes']['shallow'], {'primary': 34000, 'twin': 34000})

        self.shelf.intake('cape', REST)
        report = self.reviews.review('cape', 'r1')
        self.assertEqual(report['adoptable_windows'], ['basin', 'sill'])
        with self.assertRaises(Conflict):
            self.delivery.collect('cape', 2, 'basin-team', ['basin'])
        whole = self.delivery.collect('cape', 2, 'whole-team')
        self.assertEqual(whole['windows'], ['sill'])
        with self.assertRaises(Conflict):
            self.reviews.adjudicate('cape', 'r1', ['basin'])
        self.assertEqual(self.reviews.adoption('cape')['windows'], ['sill'])
        self.assertEqual(self.delivery.receipt('cape', 'old-sill'), self.field_pickup)
        self.assertEqual(self.field_pickup['profiles']['sill'][0]['shallow_milli'], 34200)

    def test_wait_policy_withholds_the_number_until_both_windows_are_proven(self):
        self.prepare()
        with self.assertRaises(Conflict):
            self.reviews.adjudicate('cape', 'r1')
        self.assertEqual(self.archive.tally('cape')['receipts'], 1)
        self.assertIsNone(self.reviews.status('cape')['correction'])
        self.assertEqual(self.reviews.adoption('cape')['windows'], [])

        self.shelf.intake('cape', REST)
        sealed = self.reviews.adjudicate('cape', 'r1')
        self.assertEqual(sealed['edition'], 2)
        self.assertEqual(sealed['windows'], ['basin', 'sill'])
        whole = self.delivery.collect('cape', 2, 'whole-team')
        self.assertEqual(sorted(whole['profiles']), ['basin', 'sill'])
        self.assertEqual([(point['shallow_milli'], point['deep_milli']) for point in whole['profiles']['basin']],
                         [(33900, 33930), (33900, 33930)])
        self.assertEqual(whole['profiles']['sill'][0]['shallow_milli'], 34000)
        self.assertEqual(self.delivery.receipt('cape', 'old-sill'), self.field_pickup)

    def test_omitted_windows_deliver_the_whole_leg_not_the_ready_part(self):
        self.prepare(without_offset())
        with self.assertRaises(Conflict):
            self.reviews.adjudicate('cape', 'r1', ['basin'])
        sealed = self.reviews.adjudicate('cape', 'r1', ['sill'])
        with self.assertRaises(Conflict):
            self.reviews.adjudicate('cape', 'r1')
        with self.assertRaises(Conflict):
            self.reviews.adjudicate('cape', 'r1', ['sill'])
        self.assertEqual(sealed['windows'], ['sill'])

    def test_new_request_scope_cannot_grow_on_retry(self):
        self.prepare()
        self.reviews.adjudicate('cape', 'r1', ['sill'])
        first = self.delivery.collect('cape', 2, 'team', ['sill'])
        self.assertEqual(self.delivery.collect('cape', 2, 'team', ['sill']), first)
        with self.assertRaises(Conflict):
            self.delivery.collect('cape', 2, 'team')
        with self.assertRaises(Conflict):
            self.delivery.collect('cape', 2, 'team', ['basin'])
        self.assertEqual(self.delivery.adoption('cape', 2)['receipts'][0]['windows'], ['sill'])

    def test_sealed_correction_number_content_windows_and_summary_are_immutable(self):
        self.prepare()
        sealed = self.reviews.adjudicate('cape', 'r1', ['sill'])
        self.shelf.intake('cape', REST)
        self.reviews.review('cape', 'r1')
        status = self.reviews.status('cape', 'r1')
        self.assertEqual(status['review']['adoptable_windows'], ['basin', 'sill'])
        self.assertEqual(status['edition'], 2)
        self.assertEqual(status['review']['offsets']['sill'], 200)
        again = self.reviews.status('cape')
        self.assertEqual(again['correction']['edition'], 2)
        self.assertEqual(again['correction']['seal'], sealed['seal'])
        self.assertEqual(again['correction']['windows'], ['sill'])
        self.assertEqual(again['correction']['summary']['offsets'], {'sill': 200})
        self.assertEqual(again['available_windows'], ['sill'])
        self.assertEqual(self.reviews.review('cape', 'r1')['offsets']['sill'], 200)

    def test_refused_adjudication_and_collection_leave_no_receipt_or_edition(self):
        self.prepare()
        with self.assertRaises(Conflict):
            self.reviews.adjudicate('cape', 'r1')
        with self.assertRaises(Missing):
            self.delivery.collect('cape', 2, 'early', ['sill'])
        with self.assertRaises(Missing):
            self.delivery.receipt('cape', 'early')
        self.assertEqual(self.archive.tally('cape')['editions'], 1)
        self.assertEqual(self.archive.tally('cape')['receipts'], 1)

    def test_correction_survives_reopen_and_receipt_reads(self):
        self.prepare()
        sealed = self.reviews.adjudicate('cape', 'r1', ['sill'])
        pickup = self.delivery.collect('cape', 2, 'sill-team', ['sill'])
        reopened = Corrections(Archive(self.path))
        delivery = Delivery(Archive(self.path))
        self.assertEqual(reopened.status('cape')['correction'], sealed)
        self.assertEqual(delivery.receipt('cape', 'sill-team'), pickup)
        self.assertEqual(delivery.receipt('cape', 'old-sill'), self.field_pickup)

    def test_republication_is_closed_after_a_correction_exists(self):
        self.prepare()
        self.reviews.adjudicate('cape', 'r1', ['sill'])
        rows = self.probes()
        self.books.record('cape', [row | {'revision': 2, 'milli': row['milli'] - 100} for row in rows])
        with self.assertRaises(Conflict):
            self.delivery.publish('cape')
        self.assertEqual(len(self.delivery.editions('cape')['editions']), 2)
