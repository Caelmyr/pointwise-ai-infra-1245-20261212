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

## Late reference review

A review round ties late shore material to one published field edition for a leg. The round is started by its first `review` call; a leg has at most one round, and a round anchors on the newest field edition as it stood at that moment. Field points are read from the sealed field edition, so the review can be repeated after later imports without moving its evidence base.

Only the current revision of a `source: shore`, `quality: ok` reference is evidence. A reference witnesses only its own window, cast and depth. If the same `sample` identifier is filed at more than one window/cast/depth location, that bottle witnesses none of those locations. Deck references, other windows, other casts and other depths never fill a missing location.

For each window the review requires at least two complete casts, every observed cast of the window to have both bands, current `ok` probes in both bands, and a shore reference at each cast and band. Each eligible location compares both probe readings with the reference at the same depth.

| Gap outcome | Rule | Window state |
| --- | --- | --- |
| every probe gap within 20 of zero | no shared offset | `proven_no_offset` with offset 0 |
| one shared correction of at least 100, applied with the same quantity to both probes, brings all locations within 20 of their reference | shared offset | `proven_offset` with that `offset_milli` |
| neither rule holds, or any required location has no evidence | undecidable | `pending`, no adoptable value |

The review reports every probe gap it used (`gaps_milli`), the closed band of offsets consistent with all of them (`evidence_interval_milli`), the chosen `offset_milli`, the cast numbers with complete evidence, and the `thermocline` conclusion. A window shows a real thermocline when at least two complete casts of trustworthy shore references agree on the direction of a deep-minus-shallow difference of at least 120. A thermocline can coexist with a shared probe offset. `pending` is distinct from `proven_no_offset`: only the latter carries an adoptable value of zero.

Duplicates at the same revision, out-of-order delivery and split imports cannot change a conclusion because only current rows and the sealed field points are read. Later shore rows can complete a `pending` window; they cannot withdraw an already proven window.

## Review rounds and the correction edition

A leg reviewed this round has exactly one correction edition number reserved. `review-adopt` with named `windows` spends it on those proven windows immediately. `review-adopt` without `windows` waits until every reviewed window is proven and then delivers the whole leg in one edition. The strategy is chosen by the call, not by a switch.

Once a round begins, the field edition serves only previously recorded receipts; it cannot issue new pickups. A sealed correction records its number, content, covered windows, seal and review summary together. Later evidence can refresh the review conclusion, but the sealed edition cannot gain windows, change content or be replaced by a second correction in the same round. Collecting from a correction applies to its covered windows only; omitting `windows` selects every window the edition holds, never a larger or merely ready subset. A retry keeps the original edition and scope and cannot expand it.

Receipts recorded before the review continue to read back unchanged under their original edition, windows and values.

## Local HTTP

| Method and path | Fields |
| --- | --- |
| `GET /healthz`, `GET /routes`, `GET /legs` | None |
| `GET /probe`, `GET /profile`, `GET /archive`, `GET /editions`, `GET /adoption`, `GET /review-adoption`, `GET /reference-comparison` | `leg` |
| `GET /review` | `leg`, optional `round` |
| `GET /cast` | `leg`, `window`, `cast` |
| `GET /reference` | `leg`, optional `window` and `source` |
| `GET /sample` | `leg`, `sample` |
| `GET /receipt` | `leg`, `request` |
| `POST /probe`, `POST /reference` | `leg`, `rows` |
| `POST /publish` | `leg` |
| `POST /review` | `leg`, `round` |
| `POST /review-adopt` | `leg`, `round`, optional array `windows` |
| `POST /collect` | `leg`, integer `edition`, `request`, optional array `windows` |
| `POST /verify` | `leg`, `request`, object `presented` |

GET arguments are query fields. POST needs UTF-8 JSON. A failed request has an `error` field. Input errors, missing objects and conflicting operations use status 400, 404 and 409 respectively. The server is intended for the local station or a trusted network.
