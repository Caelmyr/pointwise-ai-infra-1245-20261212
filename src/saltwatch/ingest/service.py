"""Revision-aware probe import and cast inventory."""
from dataclasses import asdict

from ..archive.service import (Feed, Missing, current_observations, integer, newest_revision_ids,
                               revision_history, token, write_observations)
from .casts import Cast, cast_document, casts_from, coverage
from .contracts import BANDS, MAX_CAST, MAX_SALINITY, PROBES, QUALITY, ProbeRow, row_list


class ProbeBook:
    def __init__(self, archive):
        self.archive = archive

    def record(self, leg, rows):
        leg = token(leg, 'leg')
        parsed = [ProbeRow.parse(row) for row in row_list(rows)]
        with self.archive.write() as conn:
            inserted, repeated = write_observations(conn, Feed.PROBES, leg,
                                                    ((row.key, row.revision, asdict(row)) for row in parsed))
        return {'leg': leg, 'inserted': inserted, 'repeated': repeated}

    def inventory(self, leg):
        leg = token(leg, 'leg')
        with self.archive.read() as conn:
            summary = list(coverage(self.current(conn, leg)))
        return {'leg': leg, 'windows': summary}

    @staticmethod
    def current(conn, leg):
        return (ProbeRow(**row) for row in current_observations(conn, Feed.PROBES, leg))

    @staticmethod
    def casts(conn, leg):
        return casts_from(ProbeBook.current(conn, leg))

    def history(self, leg, window, cast, band, probe):
        leg = token(leg, 'leg')
        row = ProbeRow.parse(dict(window=window, cast=cast, band=band, probe=probe, milli=None,
                                  quality='masked', revision=1))
        with self.archive.read() as conn:
            return revision_history(conn, Feed.PROBES, leg, row.key)

    def inspect(self, leg, window, cast):
        leg = token(leg, 'leg')
        window = token(window, 'window')
        cast = integer(cast, 'cast', 1, MAX_CAST)
        prefix = f'{window}|{cast:08d}|'
        with self.archive.read() as conn:
            identifiers = newest_revision_ids(conn, Feed.PROBES, leg, prefix)
            history = [revision_history(conn, Feed.PROBES, leg, row['rowkey']) for row in identifiers]
        if not history:
            raise Missing('cast not found')
        measured = [ProbeRow(**revisions[-1]) for revisions in history]
        detail = cast_document(next(casts_from(measured)))
        return {'leg': leg, **detail, 'readings': [dict(revisions[-1], received=len(revisions))
                                                   for revisions in history]}
