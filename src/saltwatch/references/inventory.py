"""Inventory views for the returned reference material."""
from collections import Counter, defaultdict
from dataclasses import asdict


def inventory(rows):
    windows = defaultdict(Counter)
    for row in rows:
        windows[row.window][row.source, row.quality] += 1
    return [
        {'window': window, 'records': sum(counts.values()),
         'by_source': _source_counts(counts)}
        for window, counts in sorted(windows.items())
    ]


def _source_counts(counts):
    sources = defaultdict(dict)
    for (source, quality), count in sorted(counts.items()):
        sources[source][quality] = count
    return dict(sources)


def sample_manifest(rows):
    locality = defaultdict(set)
    for row in rows:
        locality[row.sample].add((row.window, row.cast, row.band))
    return [{'sample': sample, 'locations': [dict(window=window, cast=cast, band=band)
                                             for window, cast, band in sorted(locations)]}
            for sample, locations in sorted(locality.items())]


def inspect(rows, window=None, source=None):
    selected = [row for row in rows if (window is None or row.window == window)
                and (source is None or row.source == source)]
    return {'records': [asdict(row) for row in selected], 'inventory': inventory(selected),
            'samples': sample_manifest(selected), 'missing_bands': missing_bands(selected)}


def changed_samples(history):
    """Summarize what changed when an analyst revised a reference row."""
    changes = []
    for before, after in zip(history, history[1:]):
        fields = [name for name in ('sample', 'milli', 'quality') if before[name] != after[name]]
        changes.append({'from': before['revision'], 'to': after['revision'], 'fields': fields})
    return changes


def report_sample(rows, sample):
    matches = [row for row in rows if row.sample == sample]
    if not matches:
        return None
    locations = sample_manifest(matches)[0]['locations']
    sources = sorted({row.source for row in matches})
    return {'sample': sample, 'locations': locations, 'sources': sources,
            'reused_across_locations': len(locations) > 1, 'rows': [asdict(row) for row in matches]}


def missing_bands(rows):
    by_slot = defaultdict(set)
    for row in rows:
        slot = (row.window, row.cast, row.source)
        bands = by_slot[slot]
        if row.quality == 'ok':
            bands.add(row.band)
    results = []
    for (window, cast, source), bands in sorted(by_slot.items()):
        missing = [band for band in ('shallow', 'deep') if band not in bands]
        if missing:
            results.append({'window': window, 'cast': cast, 'source': source, 'missing': missing})
    return results


def compare_sources(rows):
    """Read only reference material for casts sampled by both sources."""
    slots = defaultdict(dict)
    for row in rows:
        if row.quality == 'ok':
            slots[row.window, row.cast, row.band][row.source] = row
    output = []
    for (window, cast, band), sources in sorted(slots.items()):
        shore = sources.get('shore')
        deck = sources.get('deck')
        if shore is None or deck is None:
            continue
        output.append({'window': window, 'cast': cast, 'band': band, 'shore_sample': shore.sample,
                       'deck_sample': deck.sample, 'deck_minus_shore_milli': deck.milli - shore.milli})
    return output
