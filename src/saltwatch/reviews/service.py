"""Review rounds: late references, a sealed correction and downstream adoption."""
import json
from datetime import datetime, timezone

from ..archive.service import BadInput, Conflict, Missing, encode, token
from ..delivery.ledger import load, seal_body
from ..ingest.service import ProbeBook
from ..profiles.contracts import FieldPoint
from ..references.service import ReferenceShelf
from .evidence import review_window, shore_evidence


FIELD_KIND = 'field'
CORRECTION_KIND = 'correction'


class Corrections:
    def __init__(self, archive):
        self.archive = archive

    def review(self, leg, round_id):
        leg = token(leg, 'leg')
        round_id = token(round_id, 'round')
        with self.archive.write() as conn:
            self._line(conn, leg, round_id)
            report = self._evaluate_round(conn, leg, round_id)
            conn.execute('UPDATE review_round SET body=? WHERE leg=? AND round_id=?',
                         (encode(report), leg, round_id))
        return report

    def adjudicate(self, leg, round_id, windows=None):
        """Seal the round's one correction, optionally limited to proven windows.

        Omitted ``windows`` waits until every reviewed window is proven, so the
        whole leg is delivered at once.  A named subset spends the round's
        single edition on those windows and the rest stay undeliverable.
        """
        leg = token(leg, 'leg')
        round_id = token(round_id, 'round')
        selected = self._scope(windows)
        with self.archive.write() as conn:
            line = self._line(conn, leg, round_id)
            if line['edition'] is not None:
                raise Conflict('this review round has already sealed its correction')
            field = load(conn, leg, line['field_edition'])
            point_rows = self._field_points(conn, line['field_edition'], json.loads(field['body']))
            evidence = shore_evidence(ReferenceShelf.current(conn, leg))
            report = self._evaluate(conn, leg, round_id, field, point_rows, evidence)
            proven = {window['window'] for window in report['windows'] if window['state'] != 'pending'}
            if selected is None:
                pending = [window['window'] for window in report['windows']
                           if window['state'] == 'pending']
                if pending:
                    raise Conflict('review still pending in ' + ', '.join(pending))
                chosen = proven
            else:
                unknown = [window for window in selected if window not in point_rows]
                if unknown:
                    raise Conflict('edition does not cover ' + ', '.join(unknown))
                pending = [window for window in selected if window not in proven]
                if pending:
                    raise Conflict('review still pending in ' + ', '.join(pending))
                chosen = set(selected)
            number = self._next_number(conn, leg, line['field_edition'])
            profiles = {name: self._corrected(rows, report['offsets'][name])
                        for name, rows in point_rows.items() if name in chosen}
            result = self._save_correction(conn, leg, round_id, number, profiles, report, chosen)
        return result

    def status(self, leg, round_id=None):
        leg = token(leg, 'leg')
        if round_id is not None:
            round_id = token(round_id, 'round')
        with self.archive.read() as conn:
            if round_id is not None:
                line = self._recorded(conn, leg, round_id)
                return {'leg': leg, 'round': round_id, 'review': json.loads(line['body']),
                        'edition': line['edition']}
            rounds = []
            for line in conn.execute('SELECT * FROM review_round WHERE leg=? ORDER BY round_id', (leg,)):
                rounds.append({'round': line['round_id'], 'field_edition': line['field_edition'],
                               'edition': line['edition'], 'review': json.loads(line['body'])})
            edition = conn.execute("SELECT * FROM edition WHERE leg=? AND kind='correction'",
                                   (leg,)).fetchone()
        return {'leg': leg, 'rounds': rounds,
                'correction': None if edition is None else self._edition_document(edition),
                'available_windows': None if edition is None else list(json.loads(edition['body']))}

    def adoption(self, leg):
        leg = token(leg, 'leg')
        with self.archive.read() as conn:
            edition = conn.execute("SELECT * FROM edition WHERE leg=? AND kind='correction'",
                                   (leg,)).fetchone()
            if edition is None:
                return {'leg': leg, 'edition': None, 'windows': [], 'editable_windows': []}
            windows = list(json.loads(edition['body']))
            return {'leg': leg, 'edition': edition['number'], 'windows': windows,
                    'editable_windows': windows, 'seal': edition['seal']}

    @staticmethod
    def _scope(windows):
        if windows is None:
            return None
        if not isinstance(windows, (list, tuple)) or not windows:
            raise BadInput('windows must be a nonempty list or omitted')
        cleaned = [token(window, 'window') for window in windows]
        if len(set(cleaned)) != len(cleaned):
            raise BadInput('windows must not repeat')
        return cleaned

    def _line(self, conn, leg, round_id):
        row = conn.execute('SELECT * FROM review_round WHERE leg=? AND round_id=?',
                           (leg, round_id)).fetchone()
        if row is None:
            self._start(conn, leg, round_id)
            row = conn.execute('SELECT * FROM review_round WHERE leg=? AND round_id=?',
                               (leg, round_id)).fetchone()
        return {'field_edition': row['field_edition'], 'edition': row['edition']}

    def _recorded(self, conn, leg, round_id):
        row = conn.execute('SELECT * FROM review_round WHERE leg=? AND round_id=?',
                           (leg, round_id)).fetchone()
        if row is None:
            raise Missing('review round not found')
        return row

    def _start(self, conn, leg, round_id):
        field = conn.execute("SELECT * FROM edition WHERE leg=? AND kind='field' "
                             'ORDER BY number DESC LIMIT 1', (leg,)).fetchone()
        if field is None:
            raise Missing('the leg has no published field edition')
        if conn.execute('SELECT 1 FROM review_round WHERE leg=?', (leg,)).fetchone():
            raise Conflict('this leg already has a review round')
        if any(row['kind'] == CORRECTION_KIND for row in
               conn.execute('SELECT kind FROM edition WHERE leg=?', (leg,))):
            raise Conflict('the survey leg already sealed its correction')
        stamp = datetime.now(timezone.utc).isoformat(timespec='seconds')
        conn.execute('INSERT INTO review_round (leg,round_id,created,field_edition,body) '
                     'VALUES (?,?,?,?,?)',
                     (leg, round_id, stamp, field['number'], encode({})))
        return {'field_edition': field['number'], 'edition': None}

    def _evaluate_round(self, conn, leg, round_id):
        line = self._recorded(conn, leg, round_id)
        field = load(conn, leg, line['field_edition'])
        return self._evaluate(conn, leg, round_id, field,
                              self._field_points(conn, field['number'], json.loads(field['body'])),
                              shore_evidence(ReferenceShelf.current(conn, leg)))

    def _next_number(self, conn, leg, field_number):
        numbers = [row[0] for row in
                   conn.execute('SELECT number FROM edition WHERE leg=?', (leg,))]
        return max(numbers + [field_number]) + 1

    @staticmethod
    def _field_points(conn, number, content):
        profiles = {}
        for window, points in content.items():
            restored = []
            for point in points:
                restored.append(FieldPoint(
                    point['cast'], point['shallow_milli'], point['deep_milli'],
                    point.get('shallow_primary'), point.get('shallow_twin'),
                    point.get('deep_primary'), point.get('deep_twin')))
            profiles[window] = tuple(restored)
        return profiles

    def _evaluate(self, conn, leg, round_id, field, point_rows, evidence):
        casts = {}
        for cast in ProbeBook.casts(conn, leg):
            casts.setdefault(cast.window, []).append(cast)
        windows = []
        offsets = {}
        for window, points in point_rows.items():
            reviewed = review_window(window, casts.get(window, ()), evidence)
            windows.append(reviewed.document())
            if reviewed.state == 'proven_offset':
                offsets[window] = reviewed.offset_milli
            else:
                offsets[window] = 0
        return {
            'leg': leg, 'round': round_id, 'field_edition': field['number'],
            'windows': windows,
            'offsets': offsets,
            'adoptable_windows': [window['window'] for window in windows
                                  if window['state'] != 'pending'],
            'pending_windows': [window['window'] for window in windows
                                if window['state'] == 'pending'],
        }

    def _corrected(self, points, offset):
        rows = []
        for point in points:
            probes = point.probe_values('shallow'), point.probe_values('deep')
            entry = {'cast': point.cast,
                     'shallow_milli': point.shallow_milli - offset,
                     'deep_milli': point.deep_milli - offset,
                     'gradient_milli': point.gradient_milli,
                     'probes': {band: {'primary': (value[0] - offset) if value[0] is not None else None,
                                       'twin': (value[1] - offset) if value[1] is not None else None}
                                for band, value in zip(('shallow', 'deep'), probes)},
                     'field_shallow_milli': point.shallow_milli,
                     'field_deep_milli': point.deep_milli}
            rows.append(entry)
        return rows

    def _save_correction(self, conn, leg, round_id, number, profiles, report, chosen):
        body = encode({name: rows for name, rows in profiles.items()})
        stamp = datetime.now(timezone.utc).isoformat(timespec='seconds')
        digest = seal_body(body)
        summary = encode({'round': round_id,
                          'field_edition': report['field_edition'],
                          'offsets': {window: report['offsets'][window] for window in profiles},
                          'windows': [window for window in report['windows']
                                      if window['window'] in chosen]})
        conn.execute('INSERT INTO edition (leg,number,created,seal,body,kind,round_id,summary) '
                     'VALUES (?,?,?,?,?,?,?,?)',
                     (leg, number, stamp, digest, body, CORRECTION_KIND, round_id, summary))
        conn.execute('UPDATE review_round SET edition=? WHERE leg=? AND round_id=?',
                     (number, leg, round_id))
        row = conn.execute('SELECT * FROM edition WHERE leg=? AND number=?', (leg, number)).fetchone()
        return self._edition_document(row)

    @staticmethod
    def _edition_document(row):
        body = json.loads(row['body'])
        summary = json.loads(row['summary']) if row['summary'] else {}
        return {'leg': row['leg'], 'edition': row['number'], 'kind': row['kind'],
                'round': row['round_id'], 'created': row['created'], 'seal': row['seal'],
                'windows': list(body), 'summary': summary}
