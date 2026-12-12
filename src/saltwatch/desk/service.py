"""Bind local use cases to the same HTTP and command-line-facing services."""
from ..archive.service import Archive, BadInput, Conflict, Missing
from ..delivery.service import Delivery
from ..ingest.service import ProbeBook
from ..profiles.service import Profiles
from ..references.service import ReferenceShelf
from ..reviews.service import Corrections
from .contracts import Response, body_fields, decode_body, target


class Desk:
    def __init__(self, path):
        self.archive = Archive(path)
        self.probes = ProbeBook(self.archive)
        self.profiles = Profiles(self.archive)
        self.references = ReferenceShelf(self.archive)
        self.delivery = Delivery(self.archive)
        self.reviews = Corrections(self.archive)

    def routes(self):
        return {
            ('GET', '/healthz'): (lambda: {'status': 'ok'}, (), ()),
            ('GET', '/routes'): (self.describe, (), ()),
            ('GET', '/legs'): (lambda: {'legs': self.archive.legs()}, (), ()),
            ('GET', '/archive'): (self.archive.tally, ('leg',), ()),
            ('GET', '/reference-comparison'): (self.references.comparison, ('leg',), ()),
            ('GET', '/sample'): (self.references.sample, ('leg', 'sample'), ()),
            ('GET', '/cast'): (self.inspect_cast, ('leg', 'window', 'cast'), ()),
            ('GET', '/adoption'): (self.delivery.adoption, ('leg',), ()),
            ('GET', '/probe'): (self.probes.inventory, ('leg',), ()),
            ('GET', '/profile'): (self.profiles.status, ('leg',), ()),
            ('GET', '/reference'): (self.references.browse, ('leg',), ('window', 'source')),
            ('GET', '/editions'): (self.delivery.editions, ('leg',), ()),
            ('GET', '/receipt'): (self.delivery.receipt, ('leg', 'request'), ()),
            ('GET', '/review'): (self.review_status, ('leg',), ('round',)),
            ('GET', '/review-adoption'): (self.reviews.adoption, ('leg',), ()),
            ('POST', '/probe'): (self.probes.record, ('leg', 'rows'), ()),
            ('POST', '/verify'): (self.delivery.verify, ('leg', 'request', 'presented'), ()),
            ('POST', '/reference'): (self.references.intake, ('leg', 'rows'), ()),
            ('POST', '/publish'): (self.delivery.publish, ('leg',), ()),
            ('POST', '/review'): (self.review_round, ('leg', 'round'), ()),
            ('POST', '/review-adopt'): (self.review_adopt, ('leg', 'round'), ('windows',)),
            ('POST', '/collect'): (self.delivery.collect, ('leg', 'edition', 'request'), ('windows',)),
        }

    def review_round(self, leg, round):
        return self.reviews.review(leg, round)

    def review_status(self, leg, round=None):
        return self.reviews.status(leg, round)

    def review_adopt(self, leg, round, windows=None):
        return self.reviews.adjudicate(leg, round, windows)

    def inspect_cast(self, leg, window, cast):
        if not cast.isascii() or not cast.isdecimal() or len(cast) > 8:
            raise BadInput('cast must be a positive integer')
        return self.probes.inspect(leg, window, int(cast))

    def describe(self):
        return {'routes': [f'{method} {path}' for method, path in self.routes()]}

    def handle(self, method, path, data=b''):
        try:
            path, query = target(path)
            routes = self.routes()
            route = routes.get((method, path))
            if route is None:
                if any(endpoint == path for _, endpoint in routes):
                    return Response(405, {'error': 'method not allowed'})
                raise Missing('route not found')
            endpoint, required, optional = route
            if method == 'GET':
                fields = body_fields(query, required, optional)
            else:
                if query:
                    raise BadInput('POST does not accept query parameters')
                fields = body_fields(decode_body(data), required, optional)
            return Response(200, endpoint(**fields))
        except BadInput as exc:
            return Response(400, {'error': str(exc)})
        except Missing as exc:
            return Response(404, {'error': str(exc)})
        except Conflict as exc:
            return Response(409, {'error': str(exc)})


def serve(desk, host, port):
    from .transport import run_http

    run_http(desk, host, port)
