"""Small synthetic local regression workload; not production capacity measurement."""

import json
import platform
import tempfile
import time
from pathlib import Path

from platform_pit.contract import make_record
from platform_pit.store import PointInTime


def main():
    with tempfile.TemporaryDirectory(prefix="foundation-benchmark-") as d:
        root = Path(d)
        rows = [
            make_record(
                "synthetic",
                str(i),
                "2026-01-01T00:00:00Z",
                "2026-01-02T00:00:00Z",
                {"amount": "0.10"},
                "a" * 64,
                "2026-01-03T00:00:00Z",
            ).model_dump()
            for i in range(500)
        ]
        t = PointInTime(root / "pit.db")
        start = time.perf_counter()
        assert t.put(rows)["inserted"] == 500
        assert len(t.as_of(known_at="2026-01-04T00:00:00Z")) == 500
        elapsed = (time.perf_counter() - start) * 1000
    result = {
        "component_id": 72,
        "records": 500,
        "workload": "persist 500 revisions and query conservative as-of snapshot",
        "elapsed_ms": round(elapsed, 3),
        "budget_ms": 5000,
        "passed": elapsed < 5000,
        "environment": {
            "python": platform.python_version(),
            "system": platform.system(),
            "architecture": platform.machine(),
        },
    }
    print(json.dumps(result, indent=2))
    if not result["passed"]:
        raise SystemExit("Local regression budget exceeded")


if __name__ == "__main__":
    main()
