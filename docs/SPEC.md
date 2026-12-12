# SaltWatch data contract

## Observations

Both feeds accept a JSON array of 1 to 25,000 rows. Import selects one `leg` outside the rows. All IDs use up to 64 ASCII letters, digits, hyphens or underscores and start with a letter or digit. `cast` is an integer from 1 to 99,999,999. `band` is `shallow` or `deep`. The `milli` value is an integer from 0 to 50,000 and represents the station's salinity reading in thousandths. `quality` is `ok`, `suspect` or `masked`. Only `ok` requires a value. `revision` is a positive integer through 2,147,483,647.

| Feed | Fields shared by both feeds | Feed-specific fields |
| --- | --- | --- |
| Probe | `window`, `cast`, `band`, `milli`, `quality`, `revision` | `probe` is `primary` or `twin` |
| Reference | `window`, `cast`, `band`, `milli`, `quality`, `revision` | `source` is `shore` or `deck`, and `sample` identifies the bottle or deck material |

Current probe records follow the highest revision for the same leg, window, cast, depth and probe. The reference shelf gives each source its own revision sequence for the same location. Importing identical material at the same revision is idempotent. A conflicting value at the same revision fails the entire import. A newer `masked` value remains the current value in that slot. Earlier slot revisions remain available in the archive.

## Field profiles

A band qualifies if both probes have current `ok` rows and their readings differ by at most 20 milli. A cast needs both bands. Field values are the centers of the probe pairs and `gradient_milli` is the deep value minus the shallow value for each cast. The station provides per-window statistics and excludes entire casts from those statistics if a band fails. An all-excluded window is `unavailable` with null empty statistics. A window with at least two valid casts and no exclusions is `ready`. An `interval` report selects cast numbers in `[start, stop)` and shows which runs can be read continuously.

## Editions and receipts

Field publication requires all observed windows to be ready. Reissuing identical profiles in the current edition returns the same edition. Changed profiles receive a new monotonically increasing edition number and a seal over the encoded profiles. Edition headers expose the available window list. A new pickup applies to the current edition, can list a specific set of windows, and receives a sealed edition identifier plus the profiles in exactly the requested scope. The archive stores the pickup by leg and request key. Exact retries return the first pickup and a different edition or selection under that key is rejected. Historical receipt reads need only the leg and request key. `verify` compares a supplied copy with the stored receipt.

## Local HTTP

| Method and path | Fields |
| --- | --- |
| `GET /healthz`, `GET /routes`, `GET /legs` | None |
| `GET /probe`, `GET /profile`, `GET /archive`, `GET /editions`, `GET /adoption`, `GET /reference-comparison` | `leg` |
| `GET /cast` | `leg`, `window`, `cast` |
| `GET /reference` | `leg`, optional `window` and `source` |
| `GET /sample` | `leg`, `sample` |
| `GET /receipt` | `leg`, `request` |
| `POST /probe`, `POST /reference` | `leg`, `rows` |
| `POST /publish` | `leg` |
| `POST /collect` | `leg`, integer `edition`, `request`, optional array `windows` |
| `POST /verify` | `leg`, `request`, object `presented` |

GET arguments are query fields. POST needs UTF-8 JSON. A failed request has an `error` field. Input errors, missing objects and conflicting operations use status 400, 404 and 409 respectively. The server is intended for the local station or a trusted network.
