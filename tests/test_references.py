from saltwatch.archive.service import Archive, BadInput, Conflict, Missing
from saltwatch.references.service import ReferenceShelf

from support import Workstation


class TestReference(Workstation):
    def setUp(self):
        super().setUp()
        self.shelf = ReferenceShelf(self.archive)

    def test_shore_and_deck_are_distinct_current_slots(self):
        shore = self.reference()
        deck = self.reference(source='deck', sample='deck-a', milli=34200)
        self.shelf.intake('cape', [shore, deck])
        self.assertEqual(self.shelf.browse('cape', source='shore')['records'], [shore])
        self.assertEqual(self.shelf.browse('cape', source='deck')['records'], [deck])
        comparison = self.shelf.comparison('cape')['paired_sources']
        self.assertEqual(len(comparison), 1)
        self.assertEqual(comparison[0]['deck_minus_shore_milli'], 200)

    def test_sample_identity_reports_reuse_across_locations(self):
        self.shelf.intake('cape', [self.reference(), self.reference(window='basin')])
        view = self.shelf.sample('cape', 'bottle-a')
        self.assertTrue(view['reused_across_locations'])
        self.assertEqual([row['window'] for row in view['locations']], ['basin', 'sill'])
        with self.assertRaises(Missing):
            self.shelf.sample('cape', 'another-bottle')

    def test_revision_retains_original_evidence_on_reopen(self):
        initial = self.reference()
        changed = self.reference(revision=2, quality='masked', milli=None)
        self.shelf.intake('cape', [changed, initial])
        reopened = ReferenceShelf(Archive(self.path))
        self.assertEqual(reopened.browse('cape')['records'], [changed])
        view = reopened.history('cape', 'sill', 1, 'shallow', 'shore')
        self.assertEqual(view['records'], [initial, changed])
        self.assertEqual(view['changes'], [{'from': 1, 'to': 2, 'fields': ['milli', 'quality']}])

    def test_wrong_cast_and_low_quality_do_not_fill_inventory_gap(self):
        rows = [self.reference(), self.reference(cast=2, band='deep', sample='b'),
                self.reference(band='deep', quality='suspect', sample='c')]
        self.shelf.intake('cape', rows)
        missing = self.shelf.browse('cape')['missing_bands']
        self.assertEqual([(row['cast'], row['missing']) for row in missing], [(1, ['deep']), (2, ['shallow'])])
        self.assertEqual(self.shelf.comparison('cape')['paired_sources'], [])

    def test_conflicting_reference_revision_cannot_half_import(self):
        shore = self.reference()
        self.shelf.intake('cape', [shore])
        with self.assertRaises(Conflict):
            self.shelf.intake('cape', [self.reference(window='basin'), shore | {'milli': 33000}])
        self.assertEqual(self.shelf.browse('cape')['records'], [shore])

    def test_rejects_invalid_source_and_empty_sheets(self):
        with self.assertRaises(BadInput):
            self.shelf.intake('cape', [])
        with self.assertRaises(BadInput):
            self.shelf.intake('cape', [self.reference(source='float')])
        self.assertEqual(self.shelf.browse('cape')['inventory'], [])

    def test_station_csv_import_is_same_reference_identity_as_json(self):
        sheet = ('source,window,cast,band,sample,revision,milli,quality\r\n'
                 'shore,sill,1,shallow,bottle-a,1,34000,ok\r\n'
                 'shore,sill,1,deep,bottle-b,3,,masked\r\n')
        imported = self.shelf.intake_sheet('cape', sheet)
        self.assertEqual(imported['inserted'], 2)
        self.assertEqual(self.shelf.intake('cape', [self.reference()])['repeated'], 1)
        board = self.shelf.browse('cape', source='shore')
        deep, shallow = board['records']
        self.assertEqual((deep['milli'], deep['revision'], deep['quality']), (None, 3, 'masked'))
        self.assertEqual(shallow, self.reference())
        self.assertEqual(board['missing_bands'][0]['missing'], ['deep'])

    def test_csv_rejected_before_commit_if_later_row_has_incorrect_depth(self):
        header = 'window,cast,band,source,sample,milli,quality,revision\n'
        good = 'sill,1,shallow,shore,bottle-a,34000,ok,1\n'
        for bad in ('sill,1,thermocline,shore,bottle-b,34000,ok,1\n',
                    'sill,1,deep,shore,bottle-b,34.0,ok,1\n',
                    'sill,1,deep,shore,bottle-b,34000,ok,1,overflow\n',
                    'sill,1,deep,shore,"bottle-b,34000,ok,1\n'):
            with self.subTest(bad=bad), self.assertRaises(BadInput):
                self.shelf.intake_sheet('cape', header + good + bad)
        with self.assertRaises(BadInput):
            self.shelf.intake_sheet('cape', header)
        self.assertEqual(self.shelf.browse('cape')['records'], [])

    def test_comparison_never_mixes_different_depths_or_superseded_rows(self):
        shore = self.reference()
        deck = self.reference(source='deck', sample='deck-a', milli=34100)
        self.shelf.intake('cape', [deck, shore, deck | {'revision': 2, 'milli': None, 'quality': 'masked'},
                                   deck | {'band': 'deep', 'sample': 'deck-b'},
                                   shore | {'cast': 2, 'sample': 'bottle-b'}])
        self.assertEqual(self.shelf.comparison('cape')['paired_sources'], [])
        self.shelf.intake('cape', [shore | {'band': 'deep', 'sample': 'bottle-c'}])
        paired = self.shelf.comparison('cape')['paired_sources']
        self.assertEqual([(r['cast'], r['band'], r['deck_sample']) for r in paired], [(1, 'deep', 'deck-b')])
