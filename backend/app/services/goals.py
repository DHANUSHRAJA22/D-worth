"""Phase 5 financial goal tracking engine.

All arithmetic is exact :class:`decimal.Decimal` — zero float. Projections
(required monthly contribution, projected completion date) are assumptions
based on constant contributions and are labelled as such; they are not
guaranteed returns.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.decimals import ensure_decimal
from app.core.errors import AppError
from app.models.identity import User
from app.models.goals import FinancialGoal, GoalContribution
from app.services.audit import write_audit

ZERO = Decimal("0")
ONE = Decimal("1")
HUNDRED = Decimal("100")
DAYS_PER_MONTH = Decimal("30")

GOAL_DISCLAIMER = (
    "Projection only — not a guaranteed return. Required monthly contribution "
    "and projected completion date assume constant contributions and no market "
    "growth; actual results will vary."
)


@dataclass(frozen=True)
class GoalProgress:
    goal_id: str
    name: str
    target_amount: Decimal
    current_amount: Decimal
    progress_pct: Decimal
    remaining_amount: Decimal
    target_date: date
    months_remaining: Decimal
    required_monthly_contribution: Decimal | None
    projected_completion_date: date | None
    status: str
    is_projection: bool = True
    disclaimer: str = GOAL_DISCLAIMER


def _get_owned_goal(db: Session, user: User, goal_id) -> FinancialGoal:
    goal = db.scalar(
        select(FinancialGoal).where(
            FinancialGoal.id == goal_id, FinancialGoal.user_id == user.id
        )
    )
    if goal is None:
        raise AppError(404, "not_found", "Goal not found")
    return goal


def create_goal(
    db: Session,
    user: User,
    name: str,
    target_amount: Decimal | int | str,
    target_date: date,
    goal_type: str,
    monthly_contribution: Decimal | int | str = ZERO,
) -> FinancialGoal:
    """Create a financial goal owned by ``user``."""
    target_amount = ensure_decimal(target_amount)
    if target_amount <= ZERO:
        raise AppError(422, "validation_error", "target_amount must be > 0")
    today = datetime.now(timezone.utc).date()
    if target_date <= today:
        raise AppError(
            422, "validation_error", "target_date must be in the future"
        )
    if goal_type not in (
        "retirement", "house", "education", "emergency", "other",
    ):
        raise AppError(422, "validation_error", "Invalid goal_type")

    monthly_contribution = ensure_decimal(monthly_contribution)
    if monthly_contribution < ZERO:
        raise AppError(422, "validation_error", "monthly_contribution must be >= 0")

    goal = FinancialGoal(
        user_id=user.id,
        name=name.strip(),
        target_amount=target_amount,
        target_date=target_date,
        current_amount=ZERO,
        goal_type=goal_type,
        monthly_contribution=monthly_contribution,
        status="active",
    )
    db.add(goal)
    db.flush()
    write_audit(
        db,
        user_id=user.id,
        actor=user.email,
        entity_type="financial_goal",
        entity_id=goal.id,
        action="goal.created",
        after_state={
            "name": goal.name,
            "target_amount": str(goal.target_amount),
            "target_date": goal.target_date.isoformat(),
            "goal_type": goal.goal_type,
        },
    )
    db.commit()
    db.refresh(goal)
    return goal


def update_goal_progress(
    db: Session,
    goal_id,
    amount: Decimal | int | str,
    notes: str | None,
    user: User,
) -> FinancialGoal:
    """Add a contribution to a goal and update its current amount/status."""
    amount = ensure_decimal(amount)
    if amount <= ZERO:
        raise AppError(422, "validation_error", "amount must be > 0")
    today = datetime.now(timezone.utc).date()

    goal = _get_owned_goal(db, user, goal_id)

    contribution = GoalContribution(
        goal_id=goal.id,
        amount=amount,
        contribution_date=today,
        notes=notes,
    )
    db.add(contribution)

    new_current = goal.current_amount + amount
    goal.current_amount = new_current
    goal.updated_at = datetime.now(timezone.utc)
    if new_current >= goal.target_amount and goal.status != "achieved":
        goal.status = "achieved"

    write_audit(
        db,
        user_id=user.id,
        actor=user.email,
        entity_type="financial_goal",
        entity_id=goal.id,
        action="goal.contribution",
        after_state={
            "goal_id": str(goal.id),
            "amount": str(amount),
            "contribution_date": today.isoformat(),
            "current_amount": str(goal.current_amount),
            "target_amount": str(goal.target_amount),
            "status": goal.status,
        },
    )
    db.commit()
    db.refresh(goal)
    return goal


def compute_goal_progress(goal: FinancialGoal) -> GoalProgress:
    """Compute progress metrics for a goal.

    Projections assume constant monthly contributions and zero market growth;
    they are assumptions, not guaranteed returns.
    """
    target_amount = ensure_decimal(goal.target_amount)
    current_amount = ensure_decimal(goal.current_amount)
    if target_amount <= ZERO:
        progress_pct = ZERO
    else:
        progress_pct = (current_amount / target_amount) * HUNDRED
    remaining_amount = max(target_amount - current_amount, ZERO)

    today = datetime.now(timezone.utc).date()
    days_remaining = (goal.target_date - today).days
    months_remaining = (
        Decimal(days_remaining) / DAYS_PER_MONTH if days_remaining > 0 else ZERO
    )

    monthly_contribution = ensure_decimal(goal.monthly_contribution)
    required_monthly_contribution: Decimal | None = None
    if months_remaining > ZERO:
        required_monthly_contribution = remaining_amount / months_remaining

    projected_completion_date: date | None = None
    if monthly_contribution > ZERO and remaining_amount > ZERO:
        months_needed = remaining_amount / monthly_contribution
        projected_completion_date = today + timedelta(
            days=int((months_needed * DAYS_PER_MONTH).quantize(Decimal("1")))
        )

    return GoalProgress(
        goal_id=str(goal.id),
        name=goal.name,
        target_amount=target_amount,
        current_amount=current_amount,
        progress_pct=min(progress_pct, HUNDRED),
        remaining_amount=remaining_amount,
        target_date=goal.target_date,
        months_remaining=months_remaining,
        required_monthly_contribution=required_monthly_contribution,
        projected_completion_date=projected_completion_date,
        status=goal.status,
    )


def list_goals(db: Session, user: User) -> list[FinancialGoal]:
    """List all goals owned by ``user``, newest first."""
    return list(
        db.scalars(
            select(FinancialGoal)
            .where(FinancialGoal.user_id == user.id)
            .order_by(FinancialGoal.created_at.desc())
        ).all()
    )


__all__ = [
    "create_goal",
    "update_goal_progress",
    "compute_goal_progress",
    "list_goals",
    "GoalProgress",
]