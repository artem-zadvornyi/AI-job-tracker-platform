"""
Shared Pydantic base model.

All API response schemas inherit from `CamelModel`, which:

* Generates camelCase JSON keys from snake_case Python attributes
  (`applied_at` ↔ `appliedAt`), so the wire format matches the
  TypeScript types in `frontend/types/*` 1-to-1.
* Lets server code populate models with native snake_case names
  (`Application(applied_at="...")`) while still serializing as
  camelCase for the frontend.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class CamelModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
    )
