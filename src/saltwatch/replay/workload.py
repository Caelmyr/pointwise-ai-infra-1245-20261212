"""Generate repeatable station runs and adversarial arrival schedules."""
from collections.abc import Iterator
from random import Random

from .contracts import Workload


def row(window, cast, band, probe, milli, *, quality='ok', revision=1):
    return dict(window=window, cast=cast, band=band, probe=probe, milli=milli, quality=quality,
                revision=revision)


def sample_leg():
    raw = {'sill': (34200, 34800), 'basin': (33900, 33930)}
    rows = [row(window, cast, band, probe, amount)
            for window, profile in raw.items() for cast in range(1, 3)
            for band, amount in zip(('shallow', 'deep'), profile) for probe in ('primary', 'twin')]
    return Workload(rows, 4, tuple(sorted(raw)))


def generate(casts, seed):
    generator = Random(seed)
    rows = []
    windows = set()
    for cast in range(1, casts + 1):
        window = f'sector-{(cast - 1) // 12:04d}'
        windows.add(window)
        base = 33000 + generator.randrange(-250, 251)
        slope = generator.randrange(-30, 450)
        for band, value in (('shallow', base), ('deep', base + slope)):
            rows.append(row(window, cast, band, 'primary', value))
            rows.append(row(window, cast, band, 'twin', value + generator.randrange(-10, 11)))
    return Workload(rows, casts, tuple(sorted(windows)))


def revised(workload):
    originals = workload.rows
    amended = [row | {'revision': 2, 'milli': row['milli'] + 2}
               for index, row in enumerate(originals) if index % 9 == 0]
    resent = originals[::7]
    return originals + amended + resent


def chunks(rows, generator, maximum) -> Iterator[list[dict]]:
    start = 0
    while start < len(rows):
        stop = start + generator.randint(1, maximum)
        yield rows[start:stop]
        start = stop


def translated(rows, delta):
    return [record | {'milli': record['milli'] + delta} if record['milli'] is not None else record.copy()
            for record in rows]


def gradients(report):
    return {window['window']: {
        'by_cast': [(point['cast'], point['gradient_milli']) for point in window['points']],
        'summary': window['statistics']['gradient'], 'exclusions': window['excluded'],
    } for window in report['windows']}
