"""SaltWatch command line."""
import argparse
import os
import sys
from pathlib import Path

from .archive.service import BadInput, Conflict, Missing, decode_document, encode
from .desk.service import Desk, serve
from .replay.service import bench, demo, fuzz


def _document(path):
    try:
        return decode_document(Path(path).read_text(encoding='utf-8'))
    except UnicodeError as exc:
        raise BadInput('input file must be UTF-8') from exc


def parser():
    root = argparse.ArgumentParser(prog='saltwatch', description='Read and deliver paired salinity observations.')
    root.add_argument('--db', default=os.environ.get('SALTWATCH_DB', 'station.sqlite'))
    commands = root.add_subparsers(dest='command', required=True)

    def command(name, help_text, action, *, leg=True):
        sub = commands.add_parser(name, help=help_text)
        sub.set_defaults(action=action, needs_db=leg or name in ('legs', 'serve'))
        if leg:
            sub.add_argument('leg')
        return sub

    command('legs', 'list surveyed legs', lambda desk, _: {'legs': desk.archive.legs()}, leg=False)
    record = command('record', 'import a JSON array of probe observations',
                     lambda desk, args: desk.probes.record(args.leg, _document(args.file)))
    record.add_argument('file')
    command('probe-show', 'list acquired casts and gaps', lambda desk, args: desk.probes.inventory(args.leg))
    command('archive', 'count stored observations and pickups', lambda desk, args: desk.archive.tally(args.leg))
    cast = command('cast', 'inspect the source observations for one cast',
                   lambda desk, args: desk.probes.inspect(args.leg, args.window, args.cast))
    cast.add_argument('window')
    cast.add_argument('cast', type=int)
    command('profile', 'summarize field profiles', lambda desk, args: desk.profiles.status(args.leg))
    interval = command('interval', 'show a half-open cast interval',
                       lambda desk, args: desk.profiles.interval(args.leg, args.window, args.start, args.stop))
    interval.add_argument('window')
    interval.add_argument('start', type=int)
    interval.add_argument('stop', type=int)
    intake = command('reference-import', 'file a laboratory or deck reference sheet',
                     lambda desk, args: desk.references.intake(args.leg, _document(args.file)))
    intake.add_argument('file')
    sheet = command('reference-sheet', 'import a CSV reference sheet', lambda desk, args:
                    desk.references.intake_sheet(args.leg, Path(args.file).read_text(encoding='utf-8-sig')))
    sheet.add_argument('file')
    ref = command('reference-show', 'list current reference records',
                  lambda desk, args: desk.references.browse(args.leg, args.window, args.source))
    ref.add_argument('--window')
    ref.add_argument('--source')
    sample = command('sample', 'trace a reference bottle identifier',
                     lambda desk, args: desk.references.sample(args.leg, args.sample))
    sample.add_argument('sample')
    command('reference-comparison', 'compare independently filed reference material',
            lambda desk, args: desk.references.comparison(args.leg))
    review = command('review', 'review late shore references for a published field leg',
                     lambda desk, args: desk.reviews.review(args.leg, args.round))
    review.add_argument('round')
    adopt = command('review-adopt', 'seal the one correction edition for this review round',
                    lambda desk, args: desk.reviews.adjudicate(args.leg, args.round, args.windows))
    adopt.add_argument('round')
    adopt.add_argument('--windows', nargs='+')
    review_status = command('review-status', 'show review conclusions and any sealed correction',
                            lambda desk, args: desk.reviews.status(args.leg, args.round))
    review_status.add_argument('round', nargs='?')
    command('review-adoption', 'list the windows downstream can newly adopt',
            lambda desk, args: desk.reviews.adoption(args.leg))
    history = command('reference-history', 'show revisions of a reference slot', lambda desk, args:
                      desk.references.history(args.leg, args.window, args.cast, args.band, args.source))
    history.add_argument('window')
    history.add_argument('cast', type=int)
    history.add_argument('band')
    history.add_argument('source')
    command('publish', 'publish the complete field profiles', lambda desk, args: desk.delivery.publish(args.leg))
    command('editions', 'list edition headers', lambda desk, args: desk.delivery.editions(args.leg))
    pickup = command('collect', 'collect from the current edition',
                     lambda desk, args: desk.delivery.collect(args.leg, args.edition, args.request, args.windows))
    pickup.add_argument('edition', type=int)
    pickup.add_argument('request')
    pickup.add_argument('--windows', nargs='+')
    receipt = command('receipt', 'retrieve an earlier pickup',
                      lambda desk, args: desk.delivery.receipt(args.leg, args.request))
    receipt.add_argument('request')
    verify = command('verify', 'verify a portable receipt against the archive', lambda desk, args:
                     desk.delivery.verify(args.leg, args.request, _document(args.file)))
    verify.add_argument('request')
    verify.add_argument('file')
    adoption = command('adoption', 'list actual recipient scopes',
                       lambda desk, args: desk.delivery.adoption(args.leg, args.edition))
    adoption.add_argument('--edition', type=int)
    http = command('serve', 'start the local HTTP service', lambda desk, args: serve(desk, args.host, args.port), leg=False)
    http.add_argument('--host', default='127.0.0.1')
    http.add_argument('--port', default=8080, type=int)
    command('demo', 'show the field publication and pickup flow', lambda _, __: demo(), leg=False)

    for name, fn in (('bench', bench), ('fuzz', fuzz)):
        sub = command(name, f'run station {name} on disposable data',
                      lambda _, args, run=fn: run(args.casts, args.rounds, args.seed, args.max_chunk), leg=False)
        sub.add_argument('--casts', type=int, default=120)
        sub.add_argument('--rounds', type=int, default=3)
        sub.add_argument('--seed', type=int, default=47)
        sub.add_argument('--max-chunk', type=int, default=256)
    return root


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        result = args.action(Desk(args.db) if args.needs_db else None, args)
    except (BadInput, Conflict, Missing, OSError, UnicodeError) as exc:
        print(encode({'error': str(exc)}), file=sys.stderr)
        return 2
    if result is not None:
        print(encode(result))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
