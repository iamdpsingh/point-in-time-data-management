"""Exercise the installed CLI against isolated synthetic data, leaving no service/data behind."""

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from platform_pit.contract import make_record


def main():
    executable = shutil.which("point-in-time-data-management")
    assert executable
    with tempfile.TemporaryDirectory(prefix="foundation-smoke-") as directory:
        root = Path(directory)
        env = {
            **os.environ,
            "TELEMETRY_DATABASE": str(root / "telemetry.db"),
            "INGESTION_ROOT": str(root / "ingestion"),
            "LAKEHOUSE_ROOT": str(root / "lake"),
            "POINT_IN_TIME_DATABASE": str(root / "pit.db"),
        }

        def run(*args, expected=0):
            result = subprocess.run(  # noqa: S603 — trusted installed project CLI; no shell
                [executable, *args], env=env, text=True, capture_output=True, timeout=15
            )
            assert result.returncode == expected, result.stderr
            return result.stdout

        def write(name, value):
            path = root / name
            path.write_text(json.dumps(value))
            return str(path)

        original = make_record(
            "synthetic",
            "gdp",
            "2026-01-01T00:00:00Z",
            "2026-01-02T00:00:00Z",
            {"amount": "1.00"},
            "a" * 64,
            "2026-01-03T00:00:00Z",
        ).model_dump()
        revised = make_record(
            "synthetic",
            "gdp",
            "2026-01-01T00:00:00Z",
            "2026-01-05T00:00:00Z",
            {"amount": "2.00"},
            "b" * 64,
            "2026-01-06T00:00:00Z",
        ).model_dump()
        assert (
            json.loads(run("put", "--file", write("records.json", [original, revised])))["inserted"]
            == 2
        )
        assert json.loads(run("as-of", "--known-at", "2026-01-02T00:00:00Z")) == []
        assert (
            json.loads(run("as-of", "--known-at", "2026-01-05T00:00:00Z"))[0]["payload"]["amount"]
            == "1.00"
        )
        assert (
            json.loads(run("as-of", "--known-at", "2026-01-06T00:00:00Z"))[0]["payload"]["amount"]
            == "2.00"
        )
        assert (
            len(json.loads(run("history", "--source", "synthetic", "--source-record-id", "gdp")))
            == 2
        )
    print(
        "PASS: real immutable revisions and no future-information leakage across historical queries"
    )


if __name__ == "__main__":
    main()
