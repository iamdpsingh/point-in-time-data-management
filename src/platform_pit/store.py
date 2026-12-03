"""Immutable revisions and conservative bitemporal as-of views."""

from .common import ComponentError, Database, canonical, stamp
from .contract import Record

SCHEMA = """
CREATE TABLE revisions(id TEXT PRIMARY KEY,source TEXT,source_id TEXT,event_time TEXT,available TEXT,ingested TEXT,known TEXT,body TEXT,
 UNIQUE(source,source_id,event_time,available,ingested));
CREATE INDEX lookup ON revisions(source,source_id,event_time,known);
"""


class PointInTime:
    def __init__(self, path=".local/point-in-time.db"):
        self.db = Database(path, 72, SCHEMA)

    def put(self, records):
        if not isinstance(records, list) or not 1 <= len(records) <= 10_000:
            raise ComponentError("Bounded nonempty revision batch required")
        records = [Record.model_validate(row) for row in records]
        inserted = 0
        with self.db.transaction() as db:
            for row in records:
                existing = db.execute(
                    "SELECT body FROM revisions WHERE id=?", (row.record_id,)
                ).fetchone()
                if existing:
                    # A repeated fact preserves the original first-observed envelope.
                    if Record.model_validate_json(existing[0]).identity() != row.identity():
                        raise ComponentError("Conflicting revision identity")
                    continue
                if db.execute(
                    "SELECT 1 FROM revisions WHERE source=? AND source_id=? AND event_time=? AND available=? AND ingested=?",
                    (
                        row.source,
                        row.source_record_id,
                        row.event_time,
                        row.available_at,
                        row.ingested_at,
                    ),
                ).fetchone():
                    raise ComponentError("Ambiguous revision at identical temporal coordinates")
                db.execute(
                    "INSERT INTO revisions VALUES (?,?,?,?,?,?,?,?)",
                    (
                        row.record_id,
                        row.source,
                        row.source_record_id,
                        row.event_time,
                        row.available_at,
                        row.ingested_at,
                        max(row.available_at, row.ingested_at),
                        canonical(row.model_dump()),
                    ),
                )
                inserted += 1
        return {"inserted": inserted, "duplicates": len(records) - inserted}

    def as_of(self, *, known_at, valid_at=None, source=None, source_record_id=None, limit=1000):
        known_at, valid_at = stamp(known_at), stamp(valid_at or known_at)
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 10_000:
            raise ComponentError("Invalid as-of page limit")
        with self.db.transaction() as db:
            rows = db.execute(
                """SELECT body FROM (
 SELECT body,source,source_id,ROW_NUMBER() OVER (
 PARTITION BY source,source_id ORDER BY event_time DESC,available DESC,ingested DESC,id DESC) AS rank
 FROM revisions WHERE known<=? AND event_time<=? AND (? IS NULL OR source=?) AND (? IS NULL OR source_id=?))
 WHERE rank=1 ORDER BY source,source_id LIMIT ?""",
                (known_at, valid_at, source, source, source_record_id, source_record_id, limit),
            ).fetchall()
        result = [Record.model_validate_json(row[0]) for row in rows]
        if any(
            max(r.available_at, r.ingested_at) > known_at
            or r.event_time > valid_at
            or (source is not None and r.source != source)
            or (source_record_id is not None and r.source_record_id != source_record_id)
            for r in result
        ):
            raise ComponentError("Temporal index integrity failure")
        return [r.model_dump() for r in result]

    def history(self, *, source, source_record_id, after=0, limit=1000):
        if not 1 <= limit <= 10_000 or after < 0:
            raise ComponentError("Invalid history pagination")
        with self.db.transaction() as db:
            rows = db.execute(
                "SELECT body,known FROM revisions WHERE source=? AND source_id=? ORDER BY event_time,available,ingested,id LIMIT ? OFFSET ?",
                (source, source_record_id, limit, after),
            ).fetchall()
        return [
            {"record": Record.model_validate_json(row[0]).model_dump(), "known_at": row[1]}
            for row in rows
        ]

    def replay(self, times, *, source=None):
        if not isinstance(times, list) or not 1 <= len(times) <= 100:
            raise ComponentError("Replay needs 1–100 knowledge timestamps")
        normalized = [stamp(value) for value in times]
        if normalized != sorted(set(normalized)):
            raise ComponentError("Replay times must be strictly increasing")
        # One snapshot across all replay points prevents concurrent additions changing a run.
        with self.db.transaction() as db:
            all_rows = [
                Record.model_validate_json(row[0])
                for row in db.execute("SELECT body FROM revisions")
            ]
        result = []
        for tick in normalized:
            selected = {}
            for row in all_rows:
                if (
                    (source is None or row.source == source)
                    and max(row.available_at, row.ingested_at) <= tick
                    and row.event_time <= tick
                ):
                    key = row.source, row.source_record_id
                    order = row.event_time, row.available_at, row.ingested_at, row.record_id
                    if key not in selected or order > selected[key][0]:
                        selected[key] = order, row
            result.append(
                {
                    "known_at": tick,
                    "records": [selected[k][1].model_dump() for k in sorted(selected)],
                }
            )
        return result
