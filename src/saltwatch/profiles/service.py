"""Read-only field diagnostics and export-ready field values."""
from ..archive.service import BadInput, Conflict, Missing, integer, token
from ..ingest.service import MAX_CAST, ProbeBook
from .contracts import MIN_FIELD_CASTS
from .reduce import coverage_runs, crop, reduce_leg, reduce_window


class Profiles:
    def __init__(self, archive):
        self.archive = archive

    @staticmethod
    def from_current(conn, leg):
        return reduce_leg(ProbeBook.casts(conn, leg))

    @staticmethod
    def ready_windows(profiles):
        absent = [profile.window for profile in profiles if profile.state != 'ready']
        if absent:
            raise Conflict('field evidence incomplete in ' + ', '.join(absent))
        return profiles

    def status(self, leg):
        leg = token(leg, 'leg')
        with self.archive.read() as conn:
            windows = self.from_current(conn, leg)
        ready = sum(profile.state == 'ready' for profile in windows)
        return {'leg': leg, 'known': bool(windows), 'window_count': len(windows), 'ready_count': ready,
                'min_casts': MIN_FIELD_CASTS,
                'windows': [window.document() | {'coverage': coverage_runs(window.points)} for window in windows]}

    def interval(self, leg, window, start, stop):
        leg = token(leg, 'leg')
        window = token(window, 'window')
        start = integer(start, 'start', 1, MAX_CAST)
        stop = integer(stop, 'stop', 1, MAX_CAST + 1)
        if start >= stop:
            raise BadInput('start must precede stop')
        with self.archive.read() as conn:
            casts = [cast for cast in ProbeBook.casts(conn, leg) if cast.window == window]
        if not casts:
            raise Missing('window not found')
        return crop(reduce_window(window, casts), start, stop)
