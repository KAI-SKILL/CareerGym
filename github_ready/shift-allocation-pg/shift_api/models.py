from typing import Annotated
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
Identifier = Annotated[str, StringConstraints(strict=True, min_length=1, max_length=80, pattern=r'^[A-Za-z0-9_-]+$')]
class CreateAssignment(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    shift_id: Identifier
    employee_id: Identifier
    event_id: Identifier
    site_id: Identifier | None = None
class ChangeState(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    event_id: Identifier
    expected_version: int = Field(strict=True, ge=1)
