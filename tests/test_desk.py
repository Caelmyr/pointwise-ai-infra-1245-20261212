import json
import subprocess
import sys
from pathlib import Path

from saltwatch.archive.service import encode
from saltwatch.desk.service import Desk

from support import Workstation


class TestDesk(Workstation):
    def setUp(self):
        super().setUp()
        self.desk = Desk(self.path)

    def post(self, route, data):
        return self.desk.handle('POST', route, encode(data).encode())

    def test_route_index_matches_local_service_surface(self):
        health = self.desk.handle('GET', '/healthz')
        self.assertEqual((health.status, health.body), (200, {'status': 'ok'}))
        routes = self.desk.handle('GET', '/routes').body['routes']
        self.assertIn('GET /receipt', routes)
        self.assertIn('POST /collect', routes)
        self.assertIn('GET /reference-comparison', routes)
        self.assertEqual(self.desk.handle('GET', '/collect').status, 405)
        self.assertEqual(self.desk.handle('GET', '/missing').status, 404)

    def test_actual_http_dispatch_chain_after_reopen(self):
        intake = self.post('/probe', {'leg': 'cape', 'rows': self.probes()})
        self.assertEqual((intake.status, intake.body['inserted']), (200, 16))
        edition = self.post('/publish', {'leg': 'cape'})
        self.assertEqual(edition.status, 200)
        result = self.post('/collect', {'leg': 'cape', 'edition': 1, 'request': 'ocean', 'windows': ['sill']})
        self.assertEqual(result.status, 200)
        rebooted = Desk(self.path).handle('GET', '/receipt?leg=cape&request=ocean')
        self.assertEqual(rebooted.body, result.body)
        self.assertEqual(list(rebooted.body['profiles']), ['sill'])

    def test_http_errors_follow_domain_decisions(self):
        self.assertEqual(self.post('/publish', {'leg': 'cape'}).status, 404)
        self.post('/probe', {'leg': 'cape', 'rows': self.probes()})
        self.post('/publish', {'leg': 'cape'})
        failed = self.post('/collect', {'leg': 'cape', 'edition': 1, 'request': 'wo', 'windows': ['wrong']})
        self.assertEqual(failed.status, 409)
        self.assertEqual(self.desk.handle('GET', '/receipt?leg=cape&request=wo').status, 404)
        bad = self.post('/collect', {'leg': 'cape', 'edition': '1', 'request': 'bad'})
        self.assertEqual(bad.status, 400)

    def test_protocol_rejects_duplicate_payload_and_query_parameters(self):
        malformed = self.desk.handle('POST', '/publish', b'{"leg":"cape","leg":"bank"}')
        self.assertEqual(malformed.status, 400)
        self.assertEqual(self.desk.handle('POST', '/publish', b'\xff').status, 400)
        self.assertEqual(self.desk.handle('GET', '/profile?leg=cape&leg=bank').status, 400)
        self.assertEqual(self.post('/publish?leg=cape', {'leg': 'cape'}).status, 400)

    def test_http_cast_requires_numeric_bounded_ordinal(self):
        self.post('/probe', {'leg': 'cape', 'rows': self.probes()})
        response = self.desk.handle('GET', '/cast?leg=cape&window=sill&cast=1')
        self.assertEqual(response.status, 200)
        self.assertEqual(response.body['bands']['deep']['central'], 34800)
        self.assertEqual(self.desk.handle('GET', '/cast?leg=cape&window=sill&cast=abc').status, 400)

    def test_cli_runs_against_same_persisted_material(self):
        fixture = Path(self.path.parent, 'probes.json')
        fixture.write_text(json.dumps(self.probes()), encoding='utf-8')
        prefix = [sys.executable, '-m', 'saltwatch', '--db', str(self.path)]
        cmd = subprocess.run(prefix + ['record', 'cape', str(fixture)], text=True, capture_output=True, check=True)
        self.assertEqual(json.loads(cmd.stdout)['inserted'], 16)
        from_cli = subprocess.run(prefix + ['profile', 'cape'], text=True, capture_output=True, check=True)
        via_api = self.desk.handle('GET', '/profile?leg=cape')
        self.assertEqual(json.loads(from_cli.stdout), via_api.body)

    def test_http_reference_material_survives_a_separate_client(self):
        current = self.reference()
        invalid = self.reference(window='sill', cast=2, sample='deck-b', source='deck', quality='suspect')
        first = self.post('/reference', {'leg': 'cape', 'rows': [current, invalid]})
        self.assertEqual((first.status, first.body['inserted']), (200, 2))
        again = Desk(self.path)
        shore = again.handle('GET', '/reference?leg=cape&source=shore&window=sill')
        self.assertEqual((shore.status, shore.body['records']), (200, [current]))
        note = again.handle('GET', '/sample?leg=cape&sample=deck-b')
        self.assertEqual(note.body['sources'], ['deck'])
        self.assertEqual(note.body['rows'], [invalid])
        self.assertEqual(again.handle('GET', '/sample?leg=other&sample=deck-b').status, 404)

    def test_http_verification_reports_difference_without_changing_receipt(self):
        self.post('/probe', {'leg': 'cape', 'rows': self.probes()})
        self.post('/publish', {'leg': 'cape'})
        first = self.post('/collect', {'leg': 'cape', 'edition': 1, 'request': 'signed', 'windows': ['sill']})
        confirmed = self.post('/verify', {'leg': 'cape', 'request': 'signed', 'presented': first.body})
        self.assertEqual(confirmed.status, 200)
        self.assertTrue(confirmed.body['match'])
        presented = first.body | {'profiles': {}}
        mismatch = self.post('/verify', {'leg': 'cape', 'request': 'signed', 'presented': presented})
        self.assertFalse(mismatch.body['match'])
        self.assertEqual(mismatch.body['changed'], ['profiles'])
        self.assertEqual(self.desk.handle('GET', '/receipt?leg=cape&request=signed').body, first.body)
