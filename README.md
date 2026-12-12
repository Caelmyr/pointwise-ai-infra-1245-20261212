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

## Review late references

A review round reads the sealed field edition and the current shore material. `review` records the per-window conclusion; it can be repeated as later batches arrive.

```sh
python3 -m saltwatch reference-import cape examples/cape-reference-first.json
python3 -m saltwatch review cape r1
python3 -m saltwatch review-status cape r1
```

Each window is `proven_offset` with one shared `offset_milli`, `proven_no_offset` with `offset_milli` 0, or `pending` with no adoptable value. The report lists every probe-versus-shore gap, the consistent offset interval and whether the trustworthy shore profiles show a thermocline.

One correction edition number is reserved per reviewed leg. Spend it early on proven windows:

```sh
python3 -m saltwatch review-adopt cape r1 --windows sill
python3 -m saltwatch collect cape 2 sill-team --windows sill
```

or wait and deliver the whole leg at once, which fails while any reviewed window is still pending:

```sh
python3 -m saltwatch reference-import cape examples/cape-reference-rest.json
python3 -m saltwatch review cape r1
python3 -m saltwatch review-adopt cape r1
python3 -m saltwatch collect cape 2 whole-team
python3 -m saltwatch review-adoption cape
```

Once a round begins the field edition only answers previously recorded receipts. A sealed correction never gains windows or changes content, and a refused call records nothing. Reads through `receipt` keep the original edition, windows and values.

Use `reference-sheet` for flat CSV from the shore station. Its header is identical to the JSON record fields. The [data contract](docs/SPEC.md) lists the fields and quality values.

## HTTP station

```sh
PYTHONPATH=src python3 -m saltwatch --db cape.sqlite serve --port 8080
curl http://127.0.0.1:8080/healthz
curl http://127.0.0.1:8080/routes
curl 'http://127.0.0.1:8080/receipt?leg=cape&request=old-sill'
curl -X POST -H 'Content-Type: application/json' -d '{"leg":"cape","round":"r1"}' http://127.0.0.1:8080/review
curl -X POST -H 'Content-Type: application/json' \
     -d '{"leg":"cape","round":"r1","windows":["sill"]}' http://127.0.0.1:8080/review-adopt
curl -X POST -H 'Content-Type: application/json' \
     -d '{"leg":"cape","edition":2,"request":"sill-team","windows":["sill"]}' http://127.0.0.1:8080/collect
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
