"""Evidence rules for late shore-reference review.

Every window compares the two qualified probes with same-window, same-cast,
same-depth ``shore`` references at the current revision.  A bottle identifier
that appears at more than one location cannot witness any of those locations.
Deck references, other windows, other casts and other depths never fill a gap.
"""
from collections import Counter, defaultdict
from itertools import groupby

from ..ingest.casts import MAX_PROBE_GAP
from ..ingest.contracts import BANDS, PROBES
from ..profiles.contracts import MIN_FIELD_CASTS
from .contracts import LOCATION_TOLERANCE, MIN_SHARED_OFFSET, MIN_THERMOCLINE, ReviewWindow


def _sample_count(rows):
    locations = defaultdict(set)
    for row in rows:
        locations[row.sample].add((row.window, row.cast, row.band))
    return Counter({sample: len(locations[sample]) for sample in locations})


def shore_evidence(rows):
    """Return current ``ok`` shore rows keyed by their exact location.

    Only the highest revision of each leg/window/cast/band/source slot is
    present.  Rows whose bottle was also filed at another location are dropped
    from the evidence map entirely; they cannot be used to witness either
    location.
    """
    current = list(rows)
    reused = _sample_count(current)
    evidence = {}
    for row in current:
        if row.source != 'shore' or row.quality != 'ok' or reused[row.sample] > 1:
            continue
        evidence[(row.window, row.cast, row.band)] = row
    return evidence


def _cast_evidence(cast, evidence, window):
    if cast.shallow.issue is not None or cast.deep.issue is not None:
        return None
    points = {}
    for band, pair in (('shallow', cast.shallow), ('deep', cast.deep)):
        row = evidence.get((window, cast.number, band))
        if row is None:
            return None
        points[band] = row
    return points


def _gaps(cast, reference_points):
    gaps = []
    for band in BANDS:
        shallow = cast.shallow.primary if band == 'shallow' else cast.deep.primary
        twin = cast.shallow.twin if band == 'shallow' else cast.deep.twin
        for probe, value in ((PROBES[0], shallow), (PROBES[1], twin)):
            gaps.append({'cast': cast.number, 'band': band, 'probe': probe,
                         'probe_milli': value, 'reference_milli': reference_points[band].milli,
                         'gap_milli': value - reference_points[band].milli})
    return gaps


def _offset_candidates(points):
    """Every value of a shared offset that would bring both probes within tolerance."""
    low = max(point['gap_milli'] - LOCATION_TOLERANCE for point in points)
    high = min(point['gap_milli'] + LOCATION_TOLERANCE for point in points)
    return range(low, high + 1)


def _resolve(points):
    candidates = set(_offset_candidates(points))
    if not candidates:
        return None
    span = (min(candidates), max(candidates))
    if min(abs(gap['gap_milli']) for gap in points) <= LOCATION_TOLERANCE:
        if 0 in candidates:
            return ('proven_no_offset', 0, span)
    substantial = sorted(value for value in candidates if abs(value) >= MIN_SHARED_OFFSET)
    if substantial:
        return ('proven_offset', substantial[len(substantial) // 2], span)
    return None


def _thermocline(pairs):
    if len(pairs) < MIN_FIELD_CASTS:
        return False
    signs = {1 if deep - shallow >= MIN_THERMOCLINE else -1 if deep - shallow <= -MIN_THERMOCLINE else 0
             for shallow, deep in pairs}
    return signs in ({1}, {-1})


def review_window(window, casts, evidence):
    """Review independent of arrival order, resends and batch boundaries."""
    casts = sorted(casts, key=lambda cast: cast.number)
    window_evidence = {cast.number: _cast_evidence(cast, evidence, window) for cast in casts}
    complete = [cast for cast in casts if window_evidence[cast.number] is not None]
    gaps = []
    for cast in complete:
        gaps.extend(_gaps(cast, window_evidence[cast.number]))
    profile = tuple((window_evidence[cast.number]['shallow'].milli,
                     window_evidence[cast.number]['deep'].milli) for cast in complete)

    if not complete:
        return ReviewWindow(window, 'pending', None, None, False,
                            'no complete shore references', tuple(), tuple(), None)
    if len(casts) < MIN_FIELD_CASTS or len(complete) < len(casts):
        return ReviewWindow(window, 'pending', None, None, False,
                            'incomplete cast evidence', tuple(cast.number for cast in complete),
                            tuple(gaps), None)

    thermocline = _thermocline(profile)
    verdict = _resolve(gaps) if gaps else ('proven_no_offset', 0, (0, 0))
    if verdict is None:
        return ReviewWindow(window, 'pending', None, None, thermocline,
                            'no single shared offset fits every evidence location',
                            tuple(cast.number for cast in complete), tuple(gaps),
                            (min(gaps, key=lambda gap: gap['gap_milli'])['gap_milli'],
                             max(gaps, key=lambda gap: gap['gap_milli'])['gap_milli']))
    state, offset, span = verdict
    return ReviewWindow(window, state, offset, None if offset == 0 else 'offset',
                        thermocline, None, tuple(cast.number for cast in complete),
                        tuple(gaps), span)
