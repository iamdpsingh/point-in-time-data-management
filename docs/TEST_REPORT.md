# Component 72 validation report

Date: 2026-12-03 (Asia/Kolkata). Local tested application/source revision: `bedff2647df20ab6f0932e209f8bd74f017ca2c8`. Completion scope: documented standalone local version 0.1.0.

## Automated correctness and failure tests

Command: `uv run pytest -q --cov=platform_pit --cov-report=term-missing --cov-fail-under=90`

**20 passed**, no warnings, **98.89% statement coverage**; the predeclared 90% minimum passed. [Raw test and coverage output](test-results.txt). Test source records independent expected values/invariants, rejected inputs, failure/restart behavior and concurrency where applicable. Coverage does not certify correctness/security by itself.

## Executable checks

- `uv run ruff check .`: [passed](lint-results.txt).
- `uv run ruff format --check .`: [passed](format-results.txt).
- `uv run python scripts/smoke.py`: actual installed CLI [passed](smoke-results.txt) using isolated synthetic data.
- `uv run pip-audit --skip-editable --format=json`: no known third-party dependency vulnerabilities reported ([machine-readable result](dependency-audit.json)); local application logic is excluded from that advisory scan.
- `uv build`: source distribution and wheel [built](build-results.txt). Wheel SPDX MIT metadata, owner and bundled LICENSE were also inspected.

## Performance evidence

`uv run python scripts/benchmark.py`: persist 500 revisions and query conservative as-of snapshot. Measured **18.411 ms**, passing the predeclared **5000 ms** local regression budget. [Environment, workload and raw measurements](benchmark.json).

The workload is 500 synthetic records/operations on local Darwin/arm64 with Python 3.12.12. This is not a production throughput, latency SLO or institutional-capacity claim.

## Real seven-component integration

`uv run python scripts/integration_pipeline.py` passed using the actual installed CLI environments for components 75, 76, 77, 68, 71, 70 and 72. The [raw result](seven-component-integration.txt) covers resumed ingestion, a quarantined malformed row, quality gates, exact USD totals of 0.30 and 0.60, immutable old Parquet snapshots, compaction preserving reads, conservative historical revision selection, real failure/recovery HTTP webhooks, signed audit lineage and the real component 75-to-76 import. Only temporary synthetic data and loopback services were used.

This proves these workflows interoperate; it does not imply a deployed seven-service platform, shared remote authorization, distributed operations or production readiness. CI pins the sibling sources and repeats this integration independently.

## Scope and reproducibility

`uv.lock` pins the tested package versions. [SPECIFICATION.md](SPECIFICATION.md) defines functionality, contracts and acceptance scope; [SECURITY.md](../SECURITY.md) records operational limits and trusted-host/source assumptions. No private production data, paid vendor account, live trade or public service deployment was used. CI checks the published revision on Linux/Python 3.12 and 3.13; this local report does not claim remote execution before it occurs.
