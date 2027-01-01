"""Phase 5 financial goals API routes.

Goals are per-user resources; every operation enforces ownership. Projections
are labelled as assumptions and are not guaranteed returns.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import enforce_csrf, get_current_user, get_db
from app.core.errors import AppError
from app.models.identity import User
from app.models.goals import FinancialGoal, GoalContribution
from app.schemas.goals import (
    FinancialGoalCreate,
    FinancialGoalOut,
    FinancialGoalUpdate,
    GoalContributionCreate,
    GoalContributionOut,
    GoalProgressOut,
)
from app.services.goals import (
    compute_goal_progress,
    create_goal,
    list_goals,
    update_goal_progress,
)

router = APIRouter(
    prefix="/goals", tags=["goals"], dependencies=[Depends(enforce_csrf)]
)


def _goal_out(goal: FinancialGoal) -> FinancialGoalOut:
    progress = compute_goal_progress(goal)
    return FinancialGoalOut(
        id=str(goal.id),
        user_id=str(goal.user_id),
        name=goal.name,
        target_amount=goal.target_amount,
        target_date=goal.target_date,
        current_amount=goal.current_amount,
        goal_type=goal.goal_type,
        monthly_contribution=goal.monthly_contribution,
        status=goal.status,
        progress_pct=progress.progress_pct,
        created_at=goal.created_at.isoformat(),
        updated_at=goal.updated_at.isoformat(),
    )


@router.get(
    "", response_model=list[FinancialGoalOut], status_code=status.HTTP_200_OK
)
def list_user_goals(
    status_filter: str | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[FinancialGoalOut]:
    goals = list_goals(db, user)
    if status_filter is not None:
        goals = [g for g in goals if g.status == status_filter]
    return [_goal_out(g) for g in goals]


@router.post(
    "", response_model=FinancialGoalOut, status_code=status.HTTP_201_CREATED
)
def create_user_goal(
    payload: FinancialGoalCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> FinancialGoalOut:
    goal = create_goal(
        db,
        user,
        name=payload.name,
        target_amount=payload.target_amount,
        target_date=payload.target_date,
        goal_type=payload.goal_type,
        monthly_contribution=payload.monthly_contribution,
    )
    return _goal_out(goal)


@router.get(
    "/{goal_id}/progress", response_model=GoalProgressOut, status_code=status.HTTP_200_OK
)
def goal_progress(
    goal_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> GoalProgressOut:
    goal = db.scalar(
        __import__("sqlalchemy").select(FinancialGoal).where(
            FinancialGoal.id == goal_id, FinancialGoal.user_id == user.id
        )
    )
    if goal is None:
        raise AppError(404, "not_found", "Goal not found")
    progress = compute_goal_progress(goal)
    return GoalProgressOut(
        goal_id=progress.goal_id,
        name=progress.name,
        target_amount=progress.target_amount,
        current_amount=progress.current_amount,
        progress_pct=progress.progress_pct,
        remaining_amount=progress.remaining_amount,
        target_date=progress.target_date,
        months_remaining=progress.months_remaining,
        required_monthly_contribution=progress.required_monthly_contribution,
        projected_completion_date=progress.projected_completion_date,
        status=progress.status,
        is_projection=progress.is_projection,
        disclaimer=progress.disclaimer,
    )


@router.patch(
    "/{goal_id}", response_model=FinancialGoalOut, status_code=status.HTTP_200_OK
)
def update_user_goal(
    goal_id: UUID,
    payload: FinancialGoalUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> FinancialGoalOut:
    goal = db.scalar(
        __import__("sqlalchemy").select(FinancialGoal).where(
            FinancialGoal.id == goal_id, FinancialGoal.user_id == user.id
        )
    )
    if goal is None:
        raise AppError(404, "not_found", "Goal not found")
    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(goal, field, value)
    db.add(goal)
    db.commit()
    db.refresh(goal)
    return _goal_out(goal)


@router.post(
    "/{goal_id}/contributions",
    response_model=GoalContributionOut,
    status_code=status.HTTP_201_CREATED,
)
def add_contribution(
    goal_id: UUID,
    payload: GoalContributionCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> GoalContributionOut:
    goal = update_goal_progress(
        db,
        goal_id,
        amount=payload.amount,
        notes=payload.notes,
        user=user,
    )
    contribution = db.scalar(
        __import__("sqlalchemy").select(GoalContribution)
        .where(GoalContribution.goal_id == goal.id)
        .order_by(GoalContribution.created_at.desc())
        .limit(1)
    )
    return GoalContributionOut(
        id=str(contribution.id),
        goal_id=str(contribution.goal_id),
        amount=contribution.amount,
        contribution_date=contribution.contribution_date,
        notes=contribution.notes,
        created_at=contribution.created_at.isoformat(),
    )


@router.get(
    "/{goal_id}/contributions",
    response_model=list[GoalContributionOut],
    status_code=status.HTTP_200_OK,
)
def list_contributions(
    goal_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[GoalContributionOut]:
    from sqlalchemy import select as _select

    goal = db.scalar(
        _select(FinancialGoal).where(
            FinancialGoal.id == goal_id, FinancialGoal.user_id == user.id
        )
    )
    if goal is None:
        raise AppError(404, "not_found", "Goal not found")
    rows = list(
        db.scalars(
            _select(GoalContribution)
            .where(GoalContribution.goal_id == goal.id)
            .order_by(GoalContribution.contribution_date.desc())
        ).all()
    )
    return [
        GoalContributionOut(
            id=str(r.id),
            goal_id=str(r.goal_id),
            amount=r.amount,
            contribution_date=r.contribution_date,
            notes=r.notes,
            created_at=r.created_at.isoformat(),
        )
        for r in rows
    ]


__all__ = ["router"]