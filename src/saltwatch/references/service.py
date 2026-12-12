"""Shelf inventory for reference sheets, including superseded revisions."""
from dataclasses import asdict

from ..archive.service import Feed, Missing, current_observations, member, revision_history, token, write_observations
from ..ingest.contracts import row_list
from .contracts import REFERENCE_SOURCES, ReferenceRow
from .inventory import changed_samples, compare_sources, inspect, report_sample
from .sheets import read_sheet


class ReferenceShelf:
    def __init__(self, archive):
        self.archive = archive

    @staticmethod
    def current(conn, leg):
        return (ReferenceRow(**row) for row in current_observations(conn, Feed.REFERENCES, leg))

    def intake(self, leg, rows):
        leg = token(leg, 'leg')
        parsed = [ReferenceRow.parse(row) for row in row_list(rows)]
        with self.archive.write() as conn:
            records = ((row.key, row.revision, asdict(row)) for row in parsed)
            inserted, repeated = write_observations(conn, Feed.REFERENCES, leg, records)
        return {'leg': leg, 'inserted': inserted, 'repeated': repeated}

    def intake_sheet(self, leg, text):
        return self.intake(leg, read_sheet(text))

    def browse(self, leg, window=None, source=None):
        leg = token(leg, 'leg')
        if window is not None:
            token(window, 'window')
        if source is not None:
            member(source, 'source', REFERENCE_SOURCES)
        with self.archive.read() as conn:
            result = inspect(self.current(conn, leg), window, source)
        return {'leg': leg, **result}

    def history(self, leg, window, cast, band, source):
        leg = token(leg, 'leg')
        row = ReferenceRow.parse(dict(window=window, cast=cast, band=band, source=source, sample='placeholder',
                                      milli=None, quality='masked', revision=1))
        with self.archive.read() as conn:
            history = revision_history(conn, Feed.REFERENCES, leg, row.key)
        return {'leg': leg, 'records': history, 'changes': changed_samples(history)}

    def sample(self, leg, sample):
        leg = token(leg, 'leg')
        sample = token(sample, 'sample')
        with self.archive.read() as conn:
            view = report_sample(self.current(conn, leg), sample)
        if view is None:
            raise Missing('reference sample not found')
        return {'leg': leg, **view}

    def comparison(self, leg):
        leg = token(leg, 'leg')
        with self.archive.read() as conn:
            differences = compare_sources(self.current(conn, leg))
        return {'leg': leg, 'paired_sources': differences}
