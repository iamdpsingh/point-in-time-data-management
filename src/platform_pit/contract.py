"""Version 1 captured-fact exchange contract. Money decimals remain lexical strings."""

from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from .common import ComponentError, canonical, sha, stamp

Name = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_-]{0,63}$")]
Hash = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal[1] = 1
    record_id: Hash
    source: Name
    source_record_id: str = Field(min_length=1, max_length=256)
    event_time: str
    available_at: str
    ingested_at: str
    source_version: Hash
    payload_sha256: Hash
    payload: dict

    @field_validator("event_time", "available_at", "ingested_at", mode="before")
    @classmethod
    def normalize_time(cls, value):
        return stamp(value)

    @model_validator(mode="after")
    def verify(self):
        if self.payload_sha256 != sha(self.payload):
            raise ComponentError("Payload digest mismatch")
        if self.record_id != sha(self.identity()):
            raise ComponentError("Record identity mismatch")
        if len(canonical(self.model_dump()).encode()) > 65_536:
            raise ComponentError("Record exceeds size limit")
        return self

    def identity(self):
        return {
            k: getattr(self, k)
            for k in ["source", "source_record_id", "event_time", "available_at", "payload_sha256"]
        }


def make_record(
    source, source_record_id, event_time, available_at, payload, source_version, ingested_at
):
    core = dict(
        source=source,
        source_record_id=str(source_record_id),
        event_time=stamp(event_time),
        available_at=stamp(available_at),
        payload_sha256=sha(payload),
    )
    return Record(
        record_id=sha(core),
        source_version=source_version,
        ingested_at=ingested_at,
        payload=payload,
        **core,
    )
