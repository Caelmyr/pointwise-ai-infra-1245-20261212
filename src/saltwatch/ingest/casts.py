"""Co-located readings for each surveyed cast and band."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import groupby

from .contracts import BANDS, PROBES, ProbeRow


MAX_PROBE_GAP = 20


@dataclass(frozen=True)
class DepthPair:
    band: str
    primary: int | None
    twin: int | None
    issue: str | None

    @property
    def central(self) -> float | None:
        if self.issue is None:
            return (self.primary + self.twin) / 2
        return None


@dataclass(frozen=True)
class Cast:
    window: str
    number: int
    shallow: DepthPair
    deep: DepthPair

    @property
    def ready(self) -> bool:
        return self.shallow.issue is None and self.deep.issue is None

    def flags(self) -> dict[str, str]:
        return {pair.band: pair.issue for pair in (self.shallow, self.deep) if pair.issue}


def _depth_pair(band, slots):
    primary, twin = (slots.get((band, name)) for name in PROBES)
    values = tuple(row.milli if row and row.quality == 'ok' else None for row in (primary, twin))
    if primary is None or twin is None:
        return DepthPair(band, *values, 'missing_probe')
    if None in values:
        return DepthPair(band, *values, 'quality')
    if abs(values[0] - values[1]) > MAX_PROBE_GAP:
        return DepthPair(band, *values, 'disagreement')
    return DepthPair(band, *values, None)


def casts_from(rows):
    slots = defaultdict(dict)
    for row in rows:
        slots[row.window, row.cast][row.band, row.probe] = row
    for (window, number), pairs in sorted(slots.items()):
        yield Cast(window, number, *(_depth_pair(band, pairs) for band in BANDS))


def coverage(rows):
    for window, casts in groupby(casts_from(rows), key=lambda cast: cast.window):
        reasons = Counter()
        count = ready = 0
        for cast in casts:
            count += 1
            ready += cast.ready
            reasons.update(cast.flags().values())
        yield {'window': window, 'casts': count, 'ready': ready, 'band_flags': dict(sorted(reasons.items()))}


def cast_document(cast):
    return {
        'window': cast.window, 'cast': cast.number, 'ready': cast.ready,
        'bands': {pair.band: {'primary': pair.primary, 'twin': pair.twin, 'central': pair.central,
                              'reason': pair.issue} for pair in (cast.shallow, cast.deep)},
    }
