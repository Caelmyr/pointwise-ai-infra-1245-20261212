"""Per-window summaries for co-located measurements."""
from dataclasses import asdict
from itertools import groupby

from .contracts import FieldPoint, Summary, WindowProfile


class Moments:
    def __init__(self):
        self.count = 0
        self.mean = 0.0
        self.centered_squares = 0.0
        self.low = None
        self.high = None

    def add(self, value):
        self.count += 1
        delta = value - self.mean
        self.mean += delta / self.count
        self.centered_squares += delta * (value - self.mean)
        self.low = value if self.low is None else min(value, self.low)
        self.high = value if self.high is None else max(value, self.high)

    def summary(self):
        if not self.count:
            return Summary(0, None, None, None, None)
        variance = max(0.0, self.centered_squares / self.count)
        return Summary(self.count, self.mean, variance, self.low, self.high)


def reduce_window(window, casts):
    shallow = Moments()
    deep = Moments()
    gradient = Moments()
    points = []
    excluded = {}
    for cast in casts:
        if not cast.ready:
            excluded[cast.number] = cast.flags()
            continue
        point = FieldPoint(cast.number, cast.shallow.central, cast.deep.central,
                           cast.shallow.primary, cast.shallow.twin, cast.deep.primary, cast.deep.twin)
        shallow.add(point.shallow_milli)
        deep.add(point.deep_milli)
        gradient.add(point.gradient_milli)
        points.append(point)
    return WindowProfile(window, len(points) + len(excluded), tuple(points), excluded,
                         shallow.summary(), deep.summary(), gradient.summary())


def reduce_leg(casts):
    return [reduce_window(window, window_casts) for window, window_casts in
            groupby(casts, key=lambda cast: cast.window)]


def crop(profile, start, stop):
    selected = [point for point in profile.points if start <= point.cast < stop]
    exclusions = [{'cast': cast, 'bands': bands} for cast, bands in profile.flags.items()
                  if start <= cast < stop]
    gradient = Moments()
    for point in selected:
        gradient.add(point.gradient_milli)
    return {'window': profile.window, 'start': start, 'stop': stop,
            'points': [point.document() for point in selected], 'excluded': exclusions,
            'gradient': asdict(gradient.summary()), 'coverage': coverage_runs(selected)}


def coverage_runs(points):
    """Represent uninterrupted cast runs as half-open intervals."""
    runs = []
    start = previous = None
    for point in points:
        if previous is None:
            start = point.cast
        elif point.cast != previous + 1:
            runs.append({'start': start, 'stop': previous + 1})
            start = point.cast
        previous = point.cast
    if previous is not None:
        runs.append({'start': start, 'stop': previous + 1})
    return runs
