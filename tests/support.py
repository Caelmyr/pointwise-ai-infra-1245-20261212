"""Fixtures for temporary, reopenable station databases."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from saltwatch.archive.service import Archive
from saltwatch.replay.workload import sample_leg


class Workstation(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name, 'station.sqlite')
        self.archive = Archive(self.path)

    @staticmethod
    def probes():
        return sample_leg().rows

    @staticmethod
    def reference(**changes):
        return dict(window='sill', cast=1, band='shallow', source='shore', sample='bottle-a',
                    milli=34000, quality='ok', revision=1) | changes
