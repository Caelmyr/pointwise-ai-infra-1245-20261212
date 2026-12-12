# SaltWatch

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m saltwatch demo
PYTHONPATH=src python3 -m saltwatch bench --casts 120 --rounds 3
PYTHONPATH=src python3 -m saltwatch fuzz --casts 24 --rounds 3 --max-chunk 7
```

SaltWatch is a local field desk for paired salinity probes. It keeps probe and bottle-reference observations by leg, window, cast and depth. The field desk publishes a sealed edition and records the exact profiles that each pickup received. The application runs on Python 3.11 and uses the standard library. If pytest is available, `pytest -q` also runs the tests.

## Prepare the cape field delivery

```sh
export PYTHONPATH=src
export SALTWATCH_DB=./cape.sqlite
python3 -m saltwatch record cape examples/cape-probes.json
python3 -m saltwatch profile cape
python3 -m saltwatch publish cape
python3 -m saltwatch collect cape 1 old-sill --windows sill > old-sill.json
python3 -m saltwatch receipt cape old-sill
python3 -m saltwatch verify cape old-sill old-sill.json
```

The field profiles include two casts each for `basin` and `sill`. `collect` accepts the current edition and optionally selects named windows. `receipt` reads the original pickup after the station restarts. The CLI emits one JSON document per call and errors on stderr. Use separate station archives for independent runs of a field sample.

When reference material returns, file it by leg and use the same database to inspect it.

```sh
python3 -m saltwatch reference-import cape examples/cape-reference-first.json
python3 -m saltwatch reference-show cape --source shore --window sill
python3 -m saltwatch cast cape sill 1
python3 -m saltwatch adoption cape
```

Use `reference-sheet` for flat CSV from the shore station. Its header is identical to the JSON record fields. The [data contract](docs/SPEC.md) lists the fields and quality values.

## HTTP station

```sh
PYTHONPATH=src python3 -m saltwatch --db cape.sqlite serve --port 8080
curl http://127.0.0.1:8080/healthz
curl http://127.0.0.1:8080/routes
curl 'http://127.0.0.1:8080/receipt?leg=cape&request=old-sill'
```

Use JSON objects for `POST` requests. The [HTTP contract](docs/SPEC.md#local-http) lists the required fields.

## Container

```sh
docker compose up -d --build
curl http://127.0.0.1:24751/healthz
docker compose exec -T app python3 -m unittest discover -s tests -v
docker compose down
```

The named volume stores the station archive across container restarts.
