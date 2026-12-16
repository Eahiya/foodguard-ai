"""Alert rules and alerts."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class AlertRuleIn(BaseModel):
    name: str = Field(default="", max_length=120)
    iso3: str | None = Field(default=None, pattern=r"^[A-Za-z]{3}$")
    commodity: str | None = Field(default=None, pattern=r"^[a-z_]{2,32}$")
    threshold: float = Field(ge=0, le=1)
    horizon: Literal[1, 3] = 3
    is_active: bool = True
    email: bool = False


class AlertRuleUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    iso3: str | None = Field(default=None, pattern=r"^[A-Za-z]{3}$")
    commodity: str | None = Field(default=None, pattern=r"^[a-z_]{2,32}$")
    threshold: float | None = Field(default=None, ge=0, le=1)
    horizon: Literal[1, 3] | None = None
    is_active: bool | None = None
    email: bool | None = None


class AlertRuleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    iso3: str | None
    commodity: str | None
    threshold: float
    horizon: int
    is_active: bool
    email: bool
    created_at: datetime


class AlertOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    rule_id: int
    forecast_id: int | None
    message: str
    details: dict[str, Any]
    read_at: datetime | None
    created_at: datetime


class AlertsPage(BaseModel):
    items: list[AlertOut]
    total: int
    unread: int
    limit: int
    offset: int


class RuleCreated(AlertRuleOut):
    new_alerts: int
