"""Pydantic contracts for Phase 5 financial goals.

All monetary values are serialized as decimal strings (never floats).
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import DecimalInput, DecimalStr, OptionalDecimalStr

GoalTypeLiteral = Literal["retirement", "house", "education", "emergency", "other"]
GoalStatusLiteral = Literal["active", "achieved", "paused", "abandoned"]


def _not_future_date(v: date) -> date:
    from datetime import datetime, timezone

    if v > datetime.now(timezone.utc).date():
        raise ValueError("target_date must not be in the future")
    return v


class FinancialGoalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    name: str
    target_amount: DecimalStr
    target_date: date
    current_amount: DecimalStr
    goal_type: str
    monthly_contribution: DecimalStr
    status: str
    progress_pct: DecimalStr | None = None
    created_at: str
    updated_at: str


class FinancialGoalCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200)
    target_amount: DecimalInput = Field(gt=0)
    target_date: date
    goal_type: GoalTypeLiteral
    monthly_contribution: DecimalInput = Field(default=Decimal("0"), ge=0)

    _check_target_date = field_validator("target_date")(_not_future_date)


class FinancialGoalUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=200)
    target_amount: DecimalInput | None = Field(default=None, gt=0)
    target_date: date | None = None
    goal_type: GoalTypeLiteral | None = None
    monthly_contribution: DecimalInput | None = Field(default=None, ge=0)
    status: GoalStatusLiteral | None = None


class GoalContributionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    goal_id: str
    amount: DecimalStr
    contribution_date: date
    notes: str | None = None
    created_at: str


class GoalContributionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount: DecimalInput = Field(gt=0)
    contribution_date: date
    notes: str | None = Field(default=None, max_length=1000)

    @field_validator("contribution_date")
    @classmethod
    def _not_future(cls, v: date) -> date:
        return _not_future_date(v)


class GoalProgressOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    goal_id: str
    name: str
    target_amount: DecimalStr
    current_amount: DecimalStr
    progress_pct: DecimalStr
    remaining_amount: DecimalStr
    target_date: date
    months_remaining: DecimalStr
    required_monthly_contribution: DecimalStr
    projected_completion_date: date | None
    status: str
    is_projection: bool = True
    disclaimer: str
