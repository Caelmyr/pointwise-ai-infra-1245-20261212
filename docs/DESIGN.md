# SaltWatch design

Probe and reference batches are separate append-only sets of revisions in SQLite. The archive opens read transactions for a consistent view and takes an immediate write transaction for imports, publication and collection. SQLite WAL permits readers to finish with their original view while ingest commits a new one.

The probe book groups rows into depth pairs within an identified cast. A profile uses those pairs to produce field values and per-window coverage. The reference shelf exposes its own inventory and preserves source, sample and revision. The shelf accepts JSON rows directly and CSV sheets from the lab. Files are validated before their observations enter the archive.

The delivery book consumes a single read of the field profiles inside the publication's write transaction. Its edition carries a seal of the stored snapshot. Pickups store the exact profiles handed to the recipient together with the edition information and requested scope. Later publication moves the current edition while earlier entries remain addressable by request key. Previews and shelf inspection are operator tools. The pickup and receipt commands are the material delivery interface.

Review rounds read the sealed field edition's stored probe pairs, not live probe rows, so a late import or a probe amendment cannot move the evidence base. Shore rows enter through the existing revision shelf, and the round keeps one conclusion record per leg. A correction is written as an edition of its own with the same content seal, plus a review summary; the ledger gates new pickups to the correction and leaves recorded pickups readable by request key. One correction number is available per reviewed leg, so a partial scope ends the leg's delivery while a whole-leg scope waits for every window.

The command-line and HTTP desk use the same service objects. The replay service uses a disposable archive and checks what the station actually stores and reduces. Bench measures import plus profile processing over a seeded workload. It reports throughput, P95 elapsed time and traced peak memory.
