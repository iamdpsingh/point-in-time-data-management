"""Exercise all seven local components with synthetic data and actual installed CLIs."""

import argparse
import json
import os
import subprocess
import tempfile
import threading
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workspace", type=Path, default=Path(__file__).resolve().parents[2])
    workspace = parser.parse_args().workspace.resolve()
    own = Path(__file__).resolve().parents[1]
    slugs = [
        "financial-data-ingestion",
        "data-quality-and-reconciliation",
        "financial-data-lakehouse",
        "point-in-time-data-management",
        "system-observability",
        "audit-and-governance",
        "security-and-access-management",
    ]
    projects = {s: (own if s == "point-in-time-data-management" else workspace / s) for s in slugs}
    for project in projects.values():
        if not (project / ".venv/bin/python").exists():
            raise SystemExit("Sync all seven locked component environments before integration")
    with tempfile.TemporaryDirectory(prefix="seven-component-integration-") as directory:
        root = Path(directory)
        env = {
            **os.environ,
            "INGESTION_ROOT": str(root / "ingestion"),
            "LAKEHOUSE_ROOT": str(root / "lake"),
            "POINT_IN_TIME_DATABASE": str(root / "pit.db"),
            "TELEMETRY_DATABASE": str(root / "telemetry.db"),
            "AUDIT_DATABASE": str(root / "audit.db"),
            "AUDIT_KEY_FILE": str(root / "audit.key"),
        }

        def call(slug, *args, expected=0):
            executable = projects[slug] / ".venv/bin" / slug
            if slug == "audit-and-governance":
                executable = projects[slug] / ".venv/bin/platform-audit"
            result = subprocess.run(  # noqa: S603 — fixed trusted workspace executables, no shell
                [str(executable), *args], env=env, text=True, capture_output=True, timeout=30
            )
            assert result.returncode == expected, (
                f"{slug} exited {result.returncode}: {result.stderr}"
            )
            return json.loads(result.stdout)

        def write(name, value):
            path = root / name
            path.write_text(json.dumps(value))
            return str(path)

        def utc():
            return datetime.now(UTC).isoformat()

        source = root / "source.ndjson"

        def row(key, amount, available="2026-01-02T00:00:00Z"):
            return {
                "id": key,
                "amount": amount,
                "currency": "USD",
                "event_time": "2026-01-01T00:00:00Z",
                "available_at": available,
            }

        source.write_text(
            "\n".join([json.dumps(row("a", "0.10")), json.dumps(row("b", "0.20")), "not-json"])
        )
        config = write("source.json", {"name": "pipeline"})
        result = call(
            "financial-data-ingestion",
            "ingest",
            "--config",
            config,
            "--file",
            str(source),
            "--batch-size",
            "1",
            "--max-batches",
            "1",
        )
        assert not result["complete"]
        result = call(
            "financial-data-ingestion", "ingest", "--config", config, "--file", str(source)
        )
        assert result["complete"]
        original = call("financial-data-ingestion", "records")
        assert len(original) == 2
        assert len(call("financial-data-ingestion", "quarantine")) == 1
        originals = write("original.json", original)
        schema = {
            "columns": {
                "id": {"type": "string"},
                "amount": {"type": "decimal", "minimum": "0"},
                "currency": {"type": "string"},
                "event_time": {"type": "timestamp"},
                "available_at": {"type": "timestamp"},
            },
            "unique_by": ["id"],
        }
        rules = write("quality.json", schema)
        assert call(
            "data-quality-and-reconciliation",
            "validate",
            "--records",
            originals,
            "--rules",
            rules,
            "--as-of",
            utc(),
        )["passed"]
        totals = write(
            "totals.json",
            {
                "amount": "amount",
                "group_by": ["currency"],
                "expected": [{"currency": "USD", "amount": "0.30"}],
            },
        )
        assert call(
            "data-quality-and-reconciliation",
            "reconcile",
            "--records",
            originals,
            "--rules",
            totals,
        )["passed"]
        assert call("financial-data-lakehouse", "append", "--file", originals)["version"] == 1
        assert call("point-in-time-data-management", "put", "--file", originals)["inserted"] == 2
        first_known = max(r["ingested_at"] for r in original)
        before = (
            datetime.fromisoformat(min(r["ingested_at"] for r in original).replace("Z", "+00:00"))
            - timedelta(microseconds=1)
        ).isoformat()
        assert call("point-in-time-data-management", "as-of", "--known-at", before) == []
        source.write_text(json.dumps(row("a", "0.40", "2026-01-05T00:00:00Z")))
        assert (
            call("financial-data-ingestion", "ingest", "--config", config, "--file", str(source))[
                "inserted"
            ]
            == 1
        )
        all_rows = call("financial-data-ingestion", "records")
        revised = next(r for r in all_rows if r["payload"]["amount"] == "0.40")
        revisions = write("revision.json", [revised])
        assert call(
            "data-quality-and-reconciliation",
            "validate",
            "--records",
            revisions,
            "--rules",
            rules,
            "--as-of",
            utc(),
        )["passed"]
        assert call("financial-data-lakehouse", "append", "--file", revisions)["version"] == 2
        assert len(call("financial-data-lakehouse", "query", "--version", "1")) == 2
        assert call("point-in-time-data-management", "put", "--file", revisions)["inserted"] == 1
        old = call("point-in-time-data-management", "as-of", "--known-at", first_known)
        latest = call(
            "point-in-time-data-management", "as-of", "--known-at", revised["ingested_at"]
        )
        assert next(r for r in old if r["source_record_id"] == "a")["payload"]["amount"] == "0.10"
        assert (
            next(r for r in latest if r["source_record_id"] == "a")["payload"]["amount"] == "0.40"
        )
        latest_file = write("latest.json", latest)
        totals = write(
            "totals-latest.json",
            {
                "amount": "amount",
                "group_by": ["currency"],
                "expected": [{"currency": "USD", "amount": "0.60"}],
            },
        )
        assert call(
            "data-quality-and-reconciliation",
            "reconcile",
            "--records",
            latest_file,
            "--rules",
            totals,
        )["passed"]
        before_compact = call("financial-data-lakehouse", "query")
        assert call("financial-data-lakehouse", "compact")["rows"] == 3
        assert call("financial-data-lakehouse", "query") == before_compact
        call(
            "system-observability",
            "apply",
            "--file",
            write(
                "telemetry.json",
                [
                    {"operation": "define", "metric": "ingestion_records"},
                    {"operation": "observe", "metric": "ingestion_records", "value": 3},
                    {"operation": "define", "metric": "pipeline_errors", "kind": "gauge"},
                    {"operation": "observe", "metric": "pipeline_errors", "value": 1},
                    {
                        "operation": "rule",
                        "rule": "injected_failure",
                        "metric": "pipeline_errors",
                        "condition": "above",
                        "threshold": 0,
                    },
                ],
            ),
        )
        assert call("system-observability", "evaluate")[0]["state"] == "firing"
        notifications = []

        class Receiver(BaseHTTPRequestHandler):
            def do_POST(self):
                notifications.append(
                    json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                )
                self.send_response(200)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Receiver)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            webhook = f"http://127.0.0.1:{server.server_port}/alerts"
            assert call("system-observability", "deliver", "--webhook", webhook)["delivered"] == 1
            assert call("system-observability", "deliver", "--webhook", webhook)["delivered"] == 0
            call(
                "system-observability",
                "apply",
                "--file",
                write(
                    "recovery.json",
                    [{"operation": "observe", "metric": "pipeline_errors", "value": 0}],
                ),
            )
            assert call("system-observability", "evaluate")[0]["state"] == "inactive"
            assert call("system-observability", "deliver", "--webhook", webhook)["delivered"] == 1
            assert [n["state"] for n in notifications] == ["firing", "inactive"]
        finally:
            server.shutdown()
            server.server_close()
            thread.join()
        call("audit-and-governance", "init")
        event = {
            "event_id": "foundation-publication",
            "component_id": 70,
            "kind": "lineage",
            "actor": "synthetic-operator",
            "action": "publish",
            "resource": "facts",
            "occurred_at": utc(),
            "inputs": [
                {"id": "raw-source", "version": original[0]["source_version"]},
                {"id": "revision-source", "version": revised["source_version"]},
            ],
            "outputs": [{"id": "parquet-facts", "version": "snapshot-3"}],
        }
        call("audit-and-governance", "append", "--file", write("audit-event.json", event))
        checkpoint = write("checkpoint.json", call("audit-and-governance", "checkpoint"))
        assert call("audit-and-governance", "verify", "--checkpoint", checkpoint)[
            "checkpoint_verified"
        ]
        assert (
            len(
                call(
                    "audit-and-governance",
                    "lineage",
                    "--entity",
                    "parquet-facts",
                    "--version",
                    "snapshot-3",
                )["edges"]
            )
            == 2
        )
        audit = projects["audit-and-governance"]
        integration_env = {
            **env,
            "PATH": str(audit / ".venv/bin") + os.pathsep + env.get("PATH", ""),
        }
        result = subprocess.run(  # noqa: S603 — pinned public sibling components, synthetic loopback only
            [
                str(audit / ".venv/bin/python"),
                str(audit / "scripts/integrate_iam.py"),
                "--iam-project",
                str(projects["security-and-access-management"]),
            ],
            env=integration_env,
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert result.returncode == 0, result.stderr
        assert "PASS:" in result.stdout
    print(
        "PASS: seven-component workflow: resumed capture → quarantine/quality → exact reconciliation → immutable Parquet/time travel → revision-safe as-of → real failure/recovery webhooks → signed audit lineage; real IAM-to-audit import also passed"
    )


if __name__ == "__main__":
    main()
