import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from test_contract import fact

from platform_pit.cli import main
from platform_pit.common import ComponentError
from platform_pit.store import PointInTime


@pytest.fixture
def store(tmp_path):
    return PointInTime(tmp_path / "pit.db")


def test_revision_availability_and_actual_capture_both_gate_queries(store):
    original = fact("1.00")
    revision = fact("2.00", available="2026-01-05T00:00:00Z", ingested="2026-01-06T00:00:00Z")
    assert store.put([original, revision])["inserted"] == 2
    assert store.as_of(known_at="2026-01-02T23:59:59Z") == []
    assert store.as_of(known_at="2026-01-03T00:00:00Z")[0]["payload"]["amount"] == "1.00"
    assert store.as_of(known_at="2026-01-05T23:59:59Z")[0]["payload"]["amount"] == "1.00"
    assert store.as_of(known_at="2026-01-06T00:00:00Z")[0]["payload"]["amount"] == "2.00"
    assert store.as_of(known_at="2026-01-06T05:30:00+05:30") == store.as_of(
        known_at="2026-01-06T00:00:00Z"
    )
    assert store.as_of(known_at="2026-02-01T00:00:00Z", valid_at="2025-12-31T00:00:00Z") == []
    assert len(store.history(source="synthetic", source_record_id="gdp-2026")) == 2
    assert (
        PointInTime(store.db.path).as_of(known_at="2026-01-06T00:00:00Z")[0]["record_id"]
        == revision["record_id"]
    )


def test_backfilled_data_does_not_become_historically_known(store):
    row = fact(ingested="2026-02-01T00:00:00Z")
    store.put([row])
    assert store.as_of(known_at="2026-01-31T23:59:59Z") == []
    assert store.as_of(known_at="2026-02-01T00:00:00Z") == [row]
    assert store.put([fact(ingested="2026-03-01T00:00:00Z")])["duplicates"] == 1
    assert (
        store.history(source="synthetic", source_record_id="gdp-2026")[0]["known_at"]
        == "2026-02-01T00:00:00.000000Z"
    )


def test_late_old_publication_cannot_overwrite_newer_published_revision(store):
    newer = fact("newer", available="2026-01-05T00:00:00Z", ingested="2026-01-06T00:00:00Z")
    late = fact(
        "older-publication", available="2026-01-04T00:00:00Z", ingested="2026-01-10T00:00:00Z"
    )
    store.put([newer, late])
    assert store.as_of(known_at="2026-01-11T00:00:00Z")[0]["record_id"] == newer["record_id"]


def test_effective_time_filters_future_facts_even_if_preannounced(store):
    future = fact(event="2026-02-01T00:00:00Z", available="2026-01-02T00:00:00Z")
    store.put([future])
    assert store.as_of(known_at="2026-01-04T00:00:00Z") == []
    assert store.as_of(known_at="2026-01-04T00:00:00Z", valid_at="2026-02-01T00:00:00Z") == [future]


def test_ambiguous_same_time_revisions_roll_back_entire_batch(store):
    store.put([fact("1")])
    with pytest.raises(ComponentError):
        store.put([fact(source_id="new"), fact("2")])
    assert store.history(source="synthetic", source_record_id="new") == []
    assert len(store.as_of(known_at="2026-01-04T00:00:00Z")) == 1


def test_replay_and_filters_preserve_temporal_boundaries(store):
    store.put(
        [fact("1"), fact("2", available="2026-01-05T00:00:00Z", ingested="2026-01-06T00:00:00Z")]
    )
    times = ["2026-01-02T00:00:00Z", "2026-01-03T00:00:00Z", "2026-01-06T00:00:00Z"]
    assert [len(t["records"]) for t in store.replay(times)] == [0, 1, 1]
    assert store.replay(times)[-1]["records"][0]["payload"]["amount"] == "2"
    assert store.as_of(known_at=times[-1], source="missing") == []
    assert store.as_of(known_at=times[-1], source_record_id="missing") == []
    for invalid in [[], list(reversed(times)), [times[0], times[0]]]:
        with pytest.raises(ComponentError):
            store.replay(invalid)
    with pytest.raises(ComponentError):
        store.put([])
    with pytest.raises(ComponentError):
        store.as_of(known_at=times[-1], limit=0)
    with pytest.raises(ComponentError):
        store.history(source="s", source_record_id="x", limit=0)


def test_temporal_index_corruption_fails_closed(store):
    store.put([fact()])
    with store.db.transaction() as db:
        db.execute("UPDATE revisions SET known='2026-01-01T00:00:00.000000Z'")
    with pytest.raises(ComponentError):
        store.as_of(known_at="2026-01-02T00:00:00Z")


def test_concurrent_put_is_idempotent(store):
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: store.put([fact()]), range(8)))
    assert sum(r["inserted"] for r in results) == 1


def test_cli_operations_and_redaction(store, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("POINT_IN_TIME_DATABASE", str(store.db.path))
    path = tmp_path / "facts.json"
    path.write_text(json.dumps([fact()]))
    for args in [
        ["put", "--file", str(path)],
        ["as-of", "--known-at", "2026-01-04T00:00:00Z"],
        ["history", "--source", "synthetic", "--source-record-id", "gdp-2026"],
    ]:
        monkeypatch.setattr("sys.argv", ["point-in-time-data-management", *args])
        main()
        assert capsys.readouterr().out
    path.write_text('["2026-01-04T00:00:00Z"]')
    monkeypatch.setattr(
        "sys.argv", ["point-in-time-data-management", "replay", "--file", str(path)]
    )
    main()
    assert capsys.readouterr().out
    path.write_text('[{"password":"never-print"}]')
    monkeypatch.setattr("sys.argv", ["point-in-time-data-management", "put", "--file", str(path)])
    with pytest.raises(SystemExit):
        main()
    assert "never-print" not in capsys.readouterr().err
