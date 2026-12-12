"""Publication, collection, and historical reads for field data."""
import json

from ..archive.service import BadInput, Missing, integer, token
from ..profiles.service import Profiles
from .contracts import MAX_EDITION, Pickup
from .ledger import adoption_rows, header, load, match_copy, pick, recorded, save


class Delivery:
    def __init__(self, archive):
        self.archive = archive

    def publish(self, leg):
        leg = token(leg, 'leg')
        with self.archive.write() as conn:
            profiles = Profiles.from_current(conn, leg)
            if not profiles:
                raise Missing('no probe observations for this leg')
            return save(conn, leg, Profiles.ready_windows(profiles))

    def collect(self, leg, edition, request, windows=None):
        pickup = Pickup.parse(leg, edition, request, windows)
        with self.archive.write() as conn:
            return pick(conn, pickup)

    def receipt(self, leg, request):
        leg = token(leg, 'leg')
        request = token(request, 'request')
        with self.archive.read() as conn:
            row = recorded(conn, leg, request)
        if row is None:
            raise Missing('receipt not found')
        return json.loads(row['body'])

    def edition(self, leg, number):
        leg = token(leg, 'leg')
        number = integer(number, 'edition', 1, MAX_EDITION)
        with self.archive.read() as conn:
            return header(load(conn, leg, number)).document()

    def editions(self, leg):
        leg = token(leg, 'leg')
        with self.archive.read() as conn:
            rows = conn.execute('SELECT * FROM edition WHERE leg=? ORDER BY number DESC', (leg,))
            return {'leg': leg, 'editions': [header(row).document() for row in rows]}

    def adoption(self, leg, number=None):
        leg = token(leg, 'leg')
        if number is not None:
            number = integer(number, 'edition', 1, MAX_EDITION)
        with self.archive.read() as conn:
            rows = list(adoption_rows(conn, leg, number))
        counts = {}
        for row in rows:
            for window in row['windows']:
                counts[window] = counts.get(window, 0) + 1
        return {'leg': leg, 'edition': number, 'receipts': rows, 'adoptions_by_window': counts}

    def verify(self, leg, request, presented):
        if not isinstance(presented, dict):
            raise BadInput('the presented receipt must be an object')
        stored = self.receipt(leg, request)
        return {'leg': stored['leg'], 'request': stored['request'], 'edition': stored['edition'],
                **match_copy(stored, presented)}
