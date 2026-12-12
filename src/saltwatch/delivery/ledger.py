"""Store immutable delivery editions and exact recipient selections."""
import hashlib
import json
from datetime import datetime, timezone

from ..archive.service import Conflict, Missing, encode
from .contracts import Header


def seal_body(body):
    return hashlib.sha256(body.encode('utf-8')).hexdigest()


def checked_body(row):
    if seal_body(row['body']) != row['seal']:
        raise Conflict('edition content fails the delivery seal')
    return json.loads(row['body'])


def header(row):
    body = checked_body(row)
    document = Header(row['leg'], row['number'], row['created'], row['seal'], tuple(body)).document()
    document.update(kind=row['kind'], round=row['round_id'])
    if row['summary']:
        document['summary'] = json.loads(row['summary'])
    return document


def latest(conn, leg):
    return conn.execute('SELECT * FROM edition WHERE leg=? ORDER BY number DESC LIMIT 1', (leg,)).fetchone()


def current_field(conn, leg):
    return conn.execute("SELECT * FROM edition WHERE leg=? AND kind='field' "
                        'ORDER BY number DESC LIMIT 1', (leg,)).fetchone()


def current_correction(conn, leg):
    return conn.execute("SELECT * FROM edition WHERE leg=? AND kind='correction' "
                        'ORDER BY number DESC LIMIT 1', (leg,)).fetchone()


def load(conn, leg, number):
    row = conn.execute('SELECT * FROM edition WHERE leg=? AND number=?', (leg, number)).fetchone()
    if row is None:
        raise Missing('edition not found')
    return row


def save(conn, leg, profiles):
    body = encode({profile.window: [point.document() for point in profile.points] for profile in profiles})
    prior = current_field(conn, leg)
    if prior is not None and body == prior['body']:
        return header(prior) | {'reused': True}
    if conn.execute("SELECT 1 FROM edition WHERE leg=? AND kind='correction'", (leg,)).fetchone():
        raise Conflict('the field edition is closed for this survey leg')
    number = (latest(conn, leg)['number'] if latest(conn, leg) else 0) + 1
    stamp = datetime.now(timezone.utc).isoformat(timespec='seconds')
    digest = seal_body(body)
    conn.execute('INSERT INTO edition (leg,number,created,seal,body) VALUES (?,?,?,?,?)',
                 (leg, number, stamp, digest, body))
    return Header(leg, number, stamp, digest, tuple(sorted(profile.window for profile in profiles))).document() | {
        'reused': False, 'kind': 'field', 'round': None,
    }


def recorded(conn, leg, request):
    return conn.execute('SELECT * FROM collection WHERE leg=? AND request_id=?', (leg, request)).fetchone()


def pick(conn, command):
    selection = encode(command.windows)
    prior = recorded(conn, command.leg, command.request)
    if prior is not None:
        if prior['number'] != command.edition or prior['selection'] != selection:
            raise Conflict('request already recorded for a different edition or window selection')
        return json.loads(prior['body'])
    row = load(conn, command.leg, command.edition)
    under_review = conn.execute('SELECT 1 FROM review_round WHERE leg=?', (command.leg,)).fetchone()
    if row['kind'] == 'field' and under_review:
        raise Conflict('the field edition only serves recorded receipts after review begins')
    holding = current_correction(conn, command.leg) or current_field(conn, command.leg)
    if holding is None:
        raise Missing('no delivery is available for this leg')
    if command.edition != holding['number']:
        raise Conflict('new pickups must use the current edition')
    content = checked_body(row)
    names = command.windows if command.windows is not None else tuple(content)
    outside = sorted(set(names) - content.keys())
    if outside:
        raise Conflict('edition does not cover ' + ', '.join(outside))
    result = header(row) | {
        'request': command.request, 'windows': list(names), 'profiles': {name: content[name] for name in names},
    }
    conn.execute('INSERT INTO collection (leg,request_id,number,selection,body) VALUES (?,?,?,?,?)',
                 (command.leg, command.request, command.edition, selection, encode(result)))
    return result


def adoption_rows(conn, leg, number=None):
    sql = 'SELECT request_id,number,selection,body FROM collection WHERE leg=?'
    bindings = (leg,)
    if number is not None:
        sql += ' AND number=?'
        bindings += (number,)
    receipts = conn.execute(sql + ' ORDER BY number,request_id', bindings)
    for row in receipts:
        body = json.loads(row['body'])
        yield {'request': row['request_id'], 'edition': row['number'], 'seal': body['seal'],
               'windows': body['windows'], 'whole_leg_requested': row['selection'] == 'null'}


def match_copy(stored, presented):
    """Compare a portable receipt to the immutable pickup recorded at the station."""
    stored_keys = set(stored)
    changed = sorted(name for name in stored_keys & presented.keys()
                     if encode(stored[name]) != encode(presented[name]))
    missing = sorted(stored_keys - presented.keys())
    extra = sorted(presented.keys() - stored_keys)
    return {'match': not (changed or missing or extra), 'changed': changed, 'missing': missing, 'extra': extra}
