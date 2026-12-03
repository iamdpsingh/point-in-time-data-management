from copy import deepcopy

import pytest

from platform_pit.contract import Record, make_record


def fact(
    value="0.10",
    *,
    source_id="gdp-2026",
    event="2026-01-01T00:00:00Z",
    available="2026-01-02T00:00:00Z",
    ingested="2026-01-03T00:00:00Z",
    extra=None,
):
    payload = {
        "id": source_id,
        "amount": value,
        "currency": "USD",
        "event_time": event,
        "available_at": available,
    }
    payload.update(extra or {})
    return make_record(
        "synthetic", source_id, event, available, payload, "a" * 64, ingested
    ).model_dump()


def test_contract_exact_money_identity_and_timezone():
    row = fact("12345678901234567890.123456789012345678")
    assert row["payload"]["amount"] == "12345678901234567890.123456789012345678"
    assert Record.model_validate(row).model_dump() == row
    same = fact(ingested="2026-02-01T00:00:00Z")
    assert same["record_id"] == fact()["record_id"]
    assert fact("0.20")["record_id"] != fact()["record_id"]


@pytest.mark.parametrize(
    "change",
    [
        {"payload_sha256": "b" * 64},
        {"record_id": "b" * 64},
        {"source": "../escape"},
        {"event_time": "2026-01-01"},
        {"source_version": "short"},
        {"unknown": "never-store"},
        {"payload": {"amount": "forged"}},
    ],
)
def test_contract_rejects_forged_or_invalid_envelopes(change):
    row = deepcopy(fact())
    row.update(change)
    with pytest.raises(ValueError):
        Record.model_validate(row)


def test_contract_bounds():
    with pytest.raises(ValueError):
        fact(extra={"text": "x" * 65536})
