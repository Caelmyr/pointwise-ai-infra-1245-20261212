"""Operator tools that exercise the same local import and delivery services."""
import math
import tracemalloc
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from ..archive.service import Archive
from ..delivery.service import Delivery
from ..ingest.contracts import MAX_DOCUMENT_ROWS
from ..ingest.service import ProbeBook
from ..profiles.service import Profiles
from .contracts import ReplayPlan
from .workload import chunks, generate, gradients, revised, sample_leg, translated


def demo():
    with TemporaryDirectory() as directory:
        path = Path(directory, 'survey.sqlite')
        archive = Archive(path)
        station = ProbeBook(archive)
        field = Delivery(archive)
        load = station.record('cape', sample_leg().rows)
        edition = field.publish('cape')
        pickup = field.collect('cape', edition['edition'], 'field-sill', ['sill'])
        after_restart = Delivery(Archive(path)).receipt('cape', 'field-sill')
        source = Profiles(archive).status('cape')
        return {'import': load, 'edition': edition, 'pickup': pickup, 'persisted': pickup == after_restart,
                'window_gradients_milli': {window['window']: window['statistics']['gradient']['mean']
                                           for window in source['windows']}}


def fuzz(casts, rounds, seed, max_chunk):
    plan = ReplayPlan.build(casts, rounds, seed, max_chunk)
    payload = revised(generate(plan.casts, plan.seed))
    generator = Random(plan.seed)
    with TemporaryDirectory() as directory:
        book = ProbeBook(Archive(Path(directory, 'replay.sqlite')))
        profile = Profiles(book.archive)
        baseline = 'canonical'
        for start in range(0, len(payload), MAX_DOCUMENT_ROWS):
            book.record(baseline, payload[start:start + MAX_DOCUMENT_ROWS])
        canonical = profile.status(baseline)
        expected = canonical['windows']
        for start in range(0, len(payload), MAX_DOCUMENT_ROWS):
            book.record('translated', translated(payload[start:start + MAX_DOCUMENT_ROWS], 240))
        if gradients(profile.status('translated')) != gradients(canonical):
            raise RuntimeError('field gradients changed under a common translation')
        for index in range(plan.rounds):
            leg = f'replay-{index}'
            reordered = payload.copy()
            generator.shuffle(reordered)
            for batch in chunks(reordered, generator, plan.max_chunk):
                book.record(leg, batch)
            if profile.status(leg)['windows'] != expected:
                raise RuntimeError(f'non-reproducible cast reduction in {leg}')
    return plan.fields() | {'matched': plan.rounds, 'replay_records': len(payload), 'matches': True, 'gradient_translation_matches': True}


def bench(casts, rounds, seed, max_chunk):
    plan = ReplayPlan.build(casts, rounds, seed, max_chunk)
    workload = generate(plan.casts, plan.seed)
    generator = Random(plan.seed)
    with TemporaryDirectory() as directory:
        book = ProbeBook(Archive(Path(directory, 'bench.sqlite')))
        profile = Profiles(book.archive)
        samples = []
        traced = not tracemalloc.is_tracing()
        if traced:
            tracemalloc.start()
        try:
            for index in range(plan.rounds):
                leg = f'bench-{index}'
                start = perf_counter_ns()
                for batch in chunks(workload.rows, generator, plan.max_chunk):
                    book.record(leg, batch)
                result = profile.status(leg)
                samples.append(perf_counter_ns() - start)
                if result['window_count'] != len(workload.windows):
                    raise RuntimeError('benchmark lost a window')
            _, peak = tracemalloc.get_traced_memory()
        finally:
            if traced:
                tracemalloc.stop()
    elapsed = sum(samples) / 1e9
    p95 = sorted(samples)[math.ceil(0.95 * len(samples)) - 1] / 1e6
    return plan.fields() | {'rows': workload.samples * plan.rounds, 'throughput_rows_s': workload.samples * plan.rounds / elapsed,
                            'p95_ms': p95, 'peak_bytes': peak, 'elapsed_s': elapsed}
