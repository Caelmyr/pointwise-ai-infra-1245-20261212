"""Independent reference rows from the laboratory and deck station."""
from dataclasses import dataclass

from ..archive.service import BadInput, integer, member, token
from ..ingest.service import BANDS, MAX_CAST, MAX_SALINITY, QUALITY


REFERENCE_SOURCES = ('shore', 'deck')
MAX_REVISION = 2147483647


@dataclass(frozen=True)
class ReferenceRow:
    window: str
    cast: int
    band: str
    source: str
    sample: str
    milli: int | None
    quality: str
    revision: int

    @property
    def key(self):
        return f'{self.window}|{self.cast:08d}|{self.band}|{self.source}'

    @classmethod
    def parse(cls, row):
        if not isinstance(row, dict) or set(row) != set(cls.__annotations__):
            raise BadInput('reference row must contain window, cast, band, source, sample, milli, quality, revision')
        quality = member(row['quality'], 'quality', QUALITY)
        milli = row['milli']
        if quality == 'ok' or milli is not None:
            milli = integer(milli, 'milli', 0, MAX_SALINITY)
        return cls(window=token(row['window'], 'window'), cast=integer(row['cast'], 'cast', 1, MAX_CAST),
                   band=member(row['band'], 'band', BANDS), source=member(row['source'], 'source', REFERENCE_SOURCES),
                   sample=token(row['sample'], 'sample'), milli=milli, quality=quality,
                   revision=integer(row['revision'], 'revision', 1, MAX_REVISION))
