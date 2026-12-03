# Point-in-Time Data Management

**Component 72**, version 0.1.0, of the Global Financial Intelligence & Quantitative Trading Platform.

Immutable revisions, separate event/publication/capture times, conservative knowledge boundaries, indexed as-of views, independent effective-time queries, late-publication precedence, temporal index checks, historical revision queries and snapshot-consistent replay.

## Run an isolated end-to-end example

Requires Python 3.12+ on POSIX and [uv](https://docs.astral.sh/uv/).

```sh
uv sync --locked
uv run python scripts/smoke.py
uv run point-in-time-data-management --help
```

The smoke test uses the actual installed CLI and temporary synthetic data. It removes its data and terminates any test services; it never uses persistent credentials or production datasets.

## Interfaces and operation

- Python API: `PointInTime(path)`, `put(records)`, `as_of(known_at=..., valid_at=..., source=..., source_record_id=..., limit=...)`, `history`, `replay`.
- CLI: `put --file records.json`; `as-of --known-at UTC_TIME [--valid-at UTC_TIME]`; `history --source SOURCE --source-record-id KEY`; `replay --file times.json`.
- Set `POINT_IN_TIME_DATABASE`; default `.local/point-in-time.db`. Writes are atomic and facts are never overwritten. Exact duplicate identities preserve the originally accepted capture envelope.
- A revision becomes known at `max(available_at, ingested_at)`. Source publication time alone never makes a later download historically known. This conservative rule prevents silently using newly captured historical files in older research.
- `valid_at` defaults to `known_at`; event time must be no later than that effective-time cutoff. A preannounced future fact can be viewed only by explicitly selecting its future valid time while respecting the knowledge cutoff.
- Per source/business key, eligible facts order by event time, source publication time and capture time. Late arrival of an older publication cannot replace a newer published revision. Conflicting values at identical temporal coordinates are rejected.
- A source ID must represent the intended observation grain, e.g. a country/indicator/quarter key. The component cannot infer that grain or authenticate externally supplied timestamps.
- Queries return up to their explicit limit (maximum 10,000); select keys/sources and do not interpret a capped view as a complete larger dataset. Batches are capped at 10,000 revisions. Replay supports 1–100 increasing UTC instants and a maximum 10,000 stored revisions, read from one consistent snapshot.
- `scripts/integration_pipeline.py` additionally exercises all seven components using isolated environments, real installed CLIs, native Parquet, HTTP failure/recovery notifications, signed audit lineage, and real IAM-to-audit import.

## Verify

```sh
uv sync --locked
uv run ruff check .
uv run ruff format --check .
uv run pytest -q --cov=platform_pit --cov-report=term-missing --cov-fail-under=90
uv run python scripts/smoke.py
uv run python scripts/benchmark.py
uv run pip-audit --skip-editable
uv build
```

[Specification and decisions](docs/SPECIFICATION.md), [validation evidence](docs/TEST_REPORT.md), and [security/operational boundaries](SECURITY.md) describe the acceptance scope. CI checks Linux/Python 3.12 and 3.13. Local verification is on macOS/Python 3.12. No production deployment is included.

## Owner and license

Owned and maintained by **Dhruv Pratap Singh**. [GitHub](https://github.com/iamdpsingh) · [LinkedIn](https://in.linkedin.com/in/dhruvpratapsingh30) · [Portfolio](https://iamdpsingh.vercel.app/).

[MIT License](LICENSE); third-party dependencies and datasets retain their own rights. This component repository is public; the central planning/context repository is private.
