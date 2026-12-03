# Component 72 specification and decisions

## Acceptance scope

Immutable revisions, separate event/publication/capture times, conservative knowledge boundaries, indexed as-of views, independent effective-time queries, late-publication precedence, temporal index checks, historical revision queries and snapshot-consistent replay.

Acceptance requires the functionality above to run independently, deterministic correctness/failure/restart tests to pass, at least 90% statement coverage, real installed-CLI smoke, lint/format checks, third-party advisory scan, package build and measured local performance. The predeclared small-workload budget is 5000 ms for the 500-record operation in scripts/benchmark.py; this is a regression budget, not a production SLO.

- Python API: `PointInTime(path)`, `put(records)`, `as_of(known_at=..., valid_at=..., source=..., source_record_id=..., limit=...)`, `history`, `replay`.
- CLI: `put --file records.json`; `as-of --known-at UTC_TIME [--valid-at UTC_TIME]`; `history --source SOURCE --source-record-id KEY`; `replay --file times.json`.
- Set `POINT_IN_TIME_DATABASE`; default `.local/point-in-time.db`. Writes are atomic and facts are never overwritten. Exact duplicate identities preserve the originally accepted capture envelope.
- A revision becomes known at `max(available_at, ingested_at)`. Source publication time alone never makes a later download historically known. This conservative rule prevents silently using newly captured historical files in older research.
- `valid_at` defaults to `known_at`; event time must be no later than that effective-time cutoff. A preannounced future fact can be viewed only by explicitly selecting its future valid time while respecting the knowledge cutoff.
- Per source/business key, eligible facts order by event time, source publication time and capture time. Late arrival of an older publication cannot replace a newer published revision. Conflicting values at identical temporal coordinates are rejected.
- A source ID must represent the intended observation grain, e.g. a country/indicator/quarter key. The component cannot infer that grain or authenticate externally supplied timestamps.
- Queries return up to their explicit limit (maximum 10,000); select keys/sources and do not interpret a capped view as a complete larger dataset. Batches are capped at 10,000 revisions. Replay supports 1–100 increasing UTC instants and a maximum 10,000 stored revisions, read from one consistent snapshot.
- `scripts/integration_pipeline.py` additionally exercises all seven components using isolated environments, real installed CLIs, native Parquet, HTTP failure/recovery notifications, signed audit lineage, and real IAM-to-audit import.


## Captured-fact exchange contract v1

The public Python Record model is the inspectable schema. It requires schema_version=1, source, source_record_id, event_time, available_at, ingested_at, source_version, payload_sha256, payload and record_id. Timestamps normalize to fixed UTC microsecond strings. source_version identifies immutable raw capture bytes. payload_sha256 hashes deterministic compact/sorted ASCII JSON. record_id hashes source, source_record_id, event_time, available_at and payload_sha256; capture time/raw-snapshot version are provenance, not fact identity. Repeated facts preserve their first accepted envelope.

Money decimals are lexical strings. Float inputs are not silently converted into exact financial amounts by the quality gate. Hashes provide consistency, not external source authenticity. The contract is copied/versioned in each independent repository; the real integration test checks interoperability. It is an initial contract for components 68/71/70/72, not an imposed architecture for the remaining platform.

## Architecture and tradeoffs

The producer and host are trusted to report actual first capture and publication times. This component preserves/filters those facts, not external provenance attestation. It intentionally provides no published-time-only bypass. Verified historical vintages need a future explicit provenance design; present-day downloads will not magically become historically available. No exchange replay engine, clock service, production database migration or remote API is implied.

The module boundaries and generated command help are the current contract. Defaults are local, bounded and independently runnable; no external paid service or real financial account is required. Component-level choices do not select a universal technology stack for the other components.

## Evidence and primary references

[SQLite transactions](https://www.sqlite.org/lang_transaction.html) support atomic writes and consistent read snapshots. This implementation tests financial temporal semantics directly with independent boundary expectations rather than relying on database timestamps as evidence of source publication.

Testing includes independent expected values/invariants, malformed data, boundary conditions, restart/retry behavior, actual filesystem/SQLite behavior where used, and meaningful failure injection. No results or performance claims are inferred from code alone.
