import argparse
import os
import sqlite3

from .common import canonical, read_json
from .store import PointInTime


def main():
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=["put", "as-of", "history", "replay"])
    p.add_argument("--file")
    p.add_argument("--known-at")
    p.add_argument("--valid-at")
    p.add_argument("--source")
    p.add_argument("--source-record-id")
    p.add_argument("--limit", type=int, default=1000)
    a = p.parse_args()
    try:
        store = PointInTime(os.environ.get("POINT_IN_TIME_DATABASE", ".local/point-in-time.db"))
        if a.command == "put":
            result = store.put(read_json(a.file))
        elif a.command == "as-of":
            result = store.as_of(
                known_at=a.known_at,
                valid_at=a.valid_at,
                source=a.source,
                source_record_id=a.source_record_id,
                limit=a.limit,
            )
        elif a.command == "history":
            result = store.history(
                source=a.source, source_record_id=a.source_record_id, limit=a.limit
            )
        else:
            result = store.replay(read_json(a.file), source=a.source)
        print(canonical(result))
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error):
        p.exit(2, '{"error":"Invalid temporal input or revision storage unavailable"}\n')
