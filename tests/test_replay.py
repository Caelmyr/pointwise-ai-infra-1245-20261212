from random import Random, getstate
from unittest import TestCase

from saltwatch.archive.service import BadInput
from saltwatch.replay.service import bench, demo, fuzz
from saltwatch.replay.workload import chunks, generate, revised, sample_leg, translated


class TestReplay(TestCase):
    def test_demo_uses_real_pickup_and_archive(self):
        result = demo()
        self.assertTrue(result['persisted'])
        pickup = result['pickup']
        self.assertEqual(pickup['windows'], ['sill'])
        self.assertEqual(pickup['profiles']['sill'][0]['gradient_milli'], 600)
        self.assertEqual(result['window_gradients_milli'], {'basin': 30, 'sill': 600})

    def test_seeded_generator_keeps_global_random_state(self):
        global_state = getstate()
        self.assertEqual(generate(13, 7), generate(13, 7))
        self.assertNotEqual(generate(13, 7).rows, generate(13, 8).rows)
        self.assertEqual(generate(13, 7).windows, ('sector-0000', 'sector-0001'))
        self.assertEqual(getstate(), global_state)

    def test_chunks_preserve_unaligned_tail(self):
        payload = list(range(17))
        batches = list(chunks(payload, Random(33), 6))
        self.assertEqual(sum(batches, []), payload)
        self.assertTrue(all(1 <= len(batch) <= 6 for batch in batches))
        self.assertEqual(batches[-1][-1], 16)
        self.assertEqual(list(chunks([], Random(33), 6)), [])

    def test_single_row_replay_and_common_translation(self):
        comparison = fuzz(4, 2, 383, 1)
        self.assertTrue(comparison['matches'])
        self.assertTrue(comparison['gradient_translation_matches'])
        self.assertEqual(comparison['matched'], 2)
        control = sample_leg()
        shifted = translated(revised(control), 240)
        self.assertEqual(shifted[0]['milli'] - control.rows[0]['milli'], 240)
        self.assertEqual(control.rows[0]['milli'], 34200)

    def test_bench_returns_measured_budget_with_actual_rows(self):
        result = bench(4, 2, 12, 5)
        self.assertEqual(result['rows'], 32)
        self.assertGreater(result['p95_ms'], 0)
        self.assertGreater(result['throughput_rows_s'], 0)
        self.assertGreater(result['peak_bytes'], 0)

    def test_invalid_run_dimensions_are_rejected(self):
        with self.assertRaises(BadInput):
            fuzz(1, 2, 1, 4)
        with self.assertRaises(BadInput):
            bench(4, 2, 1, 0)

    def test_amendments_and_resends_preserve_original_payload(self):
        source = sample_leg()
        payload = revised(source)
        originals = [row for row in payload if row['revision'] == 1]
        amendments = [row for row in payload if row['revision'] == 2]
        self.assertEqual(originals[:source.samples], source.rows)
        self.assertEqual(originals[source.samples:], source.rows[::7])
        self.assertEqual(amendments, [row | {'revision': 2, 'milli': row['milli'] + 2} for row in source.rows[::9]])
