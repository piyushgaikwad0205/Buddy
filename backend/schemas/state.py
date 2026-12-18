from datetime import datetime
from enum import StrEnum

from pydantic import Field, model_validator

from backend.schemas.agents import JSONValue, STATE_PATH_PATTERN, StrictModel

APP_ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$"


class StateUpdateSource(StrEnum):
    DOM = "dom"
    AGENT = "agent"


class StatePatch(StrictModel):
    path: str = Field(pattern=STATE_PATH_PATTERN)
    base_version: int = Field(ge=0)
    value: JSONValue


class StateSyncRequest(StrictModel):
    app_id: str = Field(pattern=APP_ID_PATTERN)
    source: StateUpdateSource
    changes: list[StatePatch] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def require_unique_paths(self) -> "StateSyncRequest":
        paths = [change.path for change in self.changes]
        if len(paths) != len(set(paths)):
            raise ValueError("A state update batch cannot contain duplicate paths.")
        return self


class StateConflict(StrictModel):
    path: str
    expected_version: int
    current_version: int


class StateSnapshot(StrictModel):
    app_id: str
    version: int = Field(ge=0)
    values: dict[str, JSONValue]
    field_versions: dict[str, int]


class StateEvent(StrictModel):
    app_id: str
    version: int = Field(gt=0)
    path: str
    base_version: int = Field(ge=0)
    source: StateUpdateSource
    value: JSONValue
    created_at: datetime


class StateSyncResult(StrictModel):
    snapshot: StateSnapshot
    applied_paths: list[str]
    conflicts: list[StateConflict]
    events: list[StateEvent]
