import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

DeptName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80)]
DeptDescription = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]


class DepartmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class DepartmentCreate(BaseModel):
    name: DeptName
    description: DeptDescription | None = None


class DepartmentUpdate(BaseModel):
    name: DeptName | None = None
    description: DeptDescription | None = None
    is_active: bool | None = None
