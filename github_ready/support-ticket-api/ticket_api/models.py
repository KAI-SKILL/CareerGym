"""The HTTP contract: reject coercion and unknown fields at the boundary."""
from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


Lifecycle = Literal["open", "in_progress", "resolved"]
ServiceState = Literal["active", "maintenance"]


class Contract(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class TicketCreate(Contract):
    title: str = Field(min_length=1, max_length=160)
    affected: int = Field(ge=0, le=1_000_000)
    downtime: bool
    critical_service: bool = False
    service_state: ServiceState = "active"
    maintenance_approved: bool = False

    @field_validator("title")
    @classmethod
    def meaningful_title(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("title must contain non-whitespace text")
        return value


class TicketChanges(Contract):
    title: str | None = Field(default=None, min_length=1, max_length=160)
    affected: int | None = Field(default=None, ge=0, le=1_000_000)
    downtime: bool | None = None
    critical_service: bool | None = None
    service_state: ServiceState | None = None
    maintenance_approved: bool | None = None
    status: Lifecycle | None = None

    @model_validator(mode="after")
    def nonempty_nonnull_changes(self):
        if not self.model_fields_set:
            raise ValueError("changes must contain at least one editable field")
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("explicit null does not mean omit a change")
        return self


class TicketPatch(Contract):
    expected_version: int = Field(ge=1)
    changes: TicketChanges
