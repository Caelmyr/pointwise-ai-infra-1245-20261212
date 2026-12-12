from saltwatch.archive.service import BadInput, Missing
from saltwatch.ingest.service import ProbeBook
from saltwatch.profiles.reduce import Moments
from saltwatch.profiles.service import Profiles

from support import Workstation


class TestProfiles(Workstation):
    def setUp(self):
        super().setUp()
        self.book = ProbeBook(self.archive)
        self.service = Profiles(self.archive)

    def test_empty_and_all_masked_profiles_are_distinguishable(self):
        status = self.service.status('cape')
        self.assertFalse(status['known'])
        self.assertEqual(status['windows'], [])
        masked = [row | {'quality': 'masked', 'milli': None} for row in self.probes()]
        self.book.record('cape', masked)
        status = self.service.status('cape')
        self.assertTrue(status['known'])
        self.assertEqual(status['ready_count'], 0)
        self.assertTrue(all(window['state'] == 'unavailable' for window in status['windows']))
        empty = status['windows'][0]['statistics']['shallow']
        self.assertEqual(empty, {'count': 0, 'mean': None, 'variance': None, 'low': None, 'high': None})

    def test_stable_population_variance_at_large_offset(self):
        moments = Moments()
        for value in (10**12 - 1, 10**12 + 1):
            moments.add(value)
        self.assertEqual(moments.summary().mean, 10**12)
        self.assertEqual(moments.summary().variance, 1)
        self.book.record('cape', self.probes())
        sill = self.service.status('cape')['windows'][1]
        self.assertEqual(sill['statistics']['gradient']['variance'], 0)
        self.assertEqual(sill['statistics']['gradient']['mean'], 600)

    def test_aligned_window_and_cast_coverage(self):
        rows = self.probes()
        self.book.record('cape', rows + [row | {'cast': 5} for row in rows if row['window'] == 'sill'])
        report = self.service.status('cape')
        self.assertEqual(report['windows'][0]['coverage'], [{'start': 1, 'stop': 3}])
        self.assertEqual(report['windows'][1]['coverage'], [{'start': 1, 'stop': 3}, {'start': 5, 'stop': 6}])
        interval = self.service.interval('cape', 'sill', 2, 5)
        self.assertEqual([point['cast'] for point in interval['points']], [2])
        self.assertEqual(interval['gradient']['count'], 1)

    def test_late_bad_cast_cannot_hide_in_successful_mean(self):
        rows = self.probes()
        self.book.record('cape', rows + [rows[0] | {'cast': 3}])
        report = self.service.status('cape')
        self.assertEqual(report['ready_count'], 1)
        self.assertEqual(report['windows'][1]['state'], 'incomplete')
        self.assertEqual(report['windows'][1]['statistics']['gradient']['count'], 2)
        self.assertEqual(report['windows'][1]['excluded'][0]['cast'], 3)

    def test_profiles_are_equal_across_reverse_microbatches(self):
        rows = self.probes()
        self.book.record('cape', rows)
        for stop in range(len(rows), 0, -3):
            self.book.record('reverse', list(reversed(rows[max(stop - 3, 0):stop])))
        self.assertEqual(self.service.status('cape')['windows'], self.service.status('reverse')['windows'])

    def test_interval_requires_existing_window_and_valid_bounds(self):
        with self.assertRaises(Missing):
            self.service.interval('cape', 'sill', 1, 2)
        with self.assertRaises(BadInput):
            self.service.interval('cape', 'sill', 2, 2)

    def test_gradient_variance_uses_only_pairable_casts_and_not_depth_marginals(self):
        rows = self.probes()
        offsets = {('sill', 1, 'shallow'): 20, ('sill', 1, 'deep'): 30,
                   ('sill', 2, 'shallow'): -10, ('sill', 2, 'deep'): 0}
        changed = [row | {'milli': row['milli'] + offsets.get((row['window'], row['cast'], row['band']), 0)}
                   for row in rows]
        self.book.record('cape', changed)
        sill = self.service.status('cape')['windows'][1]
        self.assertEqual(sill['statistics']['shallow']['variance'], 225)
        self.assertEqual(sill['statistics']['deep']['variance'], 225)
        self.assertEqual(sill['statistics']['gradient']['mean'], 610)
        self.assertEqual(sill['statistics']['gradient']['variance'], 0)
        self.assertEqual([point['gradient_milli'] for point in sill['points']], [610, 610])

    def test_invalid_cast_between_ready_casts_splits_coverage(self):
        original = [row for row in self.probes() if row['window'] == 'sill']
        later = [row | {'cast': 3} for row in original if row['cast'] == 2]
        selected = [row for row in original if row['cast'] == 1 or row['probe'] == 'primary']
        self.book.record('cape', selected + later)
        interval = self.service.interval('cape', 'sill', 1, 4)
        self.assertEqual(interval['coverage'], [{'start': 1, 'stop': 2}, {'start': 3, 'stop': 4}])
        self.assertEqual(interval['excluded'], [{'cast': 2, 'bands': {'shallow': 'missing_probe',
                                                                     'deep': 'missing_probe'}}])
        self.assertEqual(interval['gradient']['count'], 2)

    def test_summary_and_published_units_retain_half_milli_resolution(self):
        rows = self.probes()
        for index, row in enumerate(rows):
            if row['window'] == 'sill' and row['band'] == 'deep' and row['probe'] == 'twin':
                rows[index] = row | {'milli': row['milli'] + 1}
        self.book.record('cape', rows)
        report = self.service.interval('cape', 'sill', 1, 3)
        self.assertEqual(report['points'][0]['deep_milli'], 34800.5)
        self.assertEqual(report['gradient']['mean'], 600.5)
        self.assertEqual(report['gradient']['variance'], 0)
