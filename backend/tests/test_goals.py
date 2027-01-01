"""Unit tests for the Phase 5 financial goal tracking engine.

All amounts are exact Decimal. Projections are assumptions, not guaranteed
returns.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.core.errors import AppError
from app.models.identity import User
from app.services.goals import (
    compute_goal_progress,
    create_goal,
    list_goals,
    update_goal_progress,
)

ZERO = Decimal("0")


def _make_goal(db, user, **kwargs):
    defaults = dict(
        name="House",
        target_amount=Decimal("5000000"),
        target_date=date.today() + timedelta(days=1000),
        goal_type="house",
    )
    defaults.update(kwargs)
    return create_goal(db, user, **defaults)


# ---------------------------------------------------------------------------
# create_goal
# ---------------------------------------------------------------------------


def test_create_goal(session_factory, user_factory):
    db = session_factory()
    user = user_factory("goal-owner@example.com")
    try:
        goal = create_goal(
            db,
            user,
            name="Retirement",
            target_amount=Decimal("10000000"),
            target_date=date.today() + timedelta(days=365 * 25),
            goal_type="retirement",
        )
        assert goal.user_id == user.id
        assert goal.name == "Retirement"
        assert goal.target_amount == Decimal("10000000")
        assert goal.current_amount == ZERO
        assert goal.status == "active"
        assert goal.goal_type == "retirement"
    finally:
        db.close()


def test_create_goal_invalid_amount(session_factory, user_factory):
    db = session_factory()
    user = user_factory("goal-owner2@example.com")
    try:
        with pytest.raises(AppError) as exc_info:
            create_goal(
                db,
                user,
                name="Bad",
                target_amount=Decimal("0"),
                target_date=date.today() + timedelta(days=100),
                goal_type="house",
            )
        assert exc_info.value.code == "validation_error"

        with pytest.raises(AppError) as exc_info:
            create_goal(
                db,
                user,
                name="Past",
                target_amount=Decimal("1000"),
                target_date=date.today() - timedelta(days=1),
                goal_type="house",
            )
        assert exc_info.value.code == "validation_error"
    finally:
        db.close()


# ---------------------------------------------------------------------------
# update_goal_progress
# ---------------------------------------------------------------------------


def test_update_goal_progress_marks_achieved(session_factory, user_factory):
    db = session_factory()
    user = user_factory("goal-progress@example.com")
    try:
        goal = _make_goal(db, user, target_amount=Decimal("100000"))
        updated = update_goal_progress(
            db, goal.id, Decimal("100000"), notes="lump sum", user=user
        )
        assert updated.current_amount == Decimal("100000")
        assert updated.status == "achieved"
    finally:
        db.close()


def test_update_goal_progress_partial(session_factory, user_factory):
    db = session_factory()
    user = user_factory("goal-partial@example.com")
    try:
        goal = _make_goal(db, user, target_amount=Decimal("100000"))
        updated = update_goal_progress(
            db, goal.id, Decimal("30000"), notes="first tranche", user=user
        )
        assert updated.current_amount == Decimal("30000")
        assert updated.status == "active"
    finally:
        db.close()


def test_update_goal_progress_rejects_non_positive(session_factory, user_factory):
    db = session_factory()
    user = user_factory("goal-neg@example.com")
    try:
        goal = _make_goal(db, user)
        with pytest.raises(AppError) as exc_info:
            update_goal_progress(db, goal.id, Decimal("0"), notes="x", user=user)
        assert exc_info.value.code == "validation_error"
    finally:
        db.close()


def test_update_goal_progress_unknown_goal_raises(session_factory, user_factory):
    db = session_factory()
    user = user_factory("goal-missing@example.com")
    try:
        import uuid

        with pytest.raises(AppError) as exc_info:
            update_goal_progress(
                db, uuid.uuid4(), Decimal("1000"), notes="x", user=user
            )
        assert exc_info.value.status_code == 404
    finally:
        db.close()


# ---------------------------------------------------------------------------
# compute_goal_progress
# ---------------------------------------------------------------------------


def test_compute_goal_progress(session_factory, user_factory):
    db = session_factory()
    user = user_factory("goal-calc@example.com")
    try:
        goal = _make_goal(
            db,
            user,
            target_amount=Decimal("100000"),
            target_date=date.today() + timedelta(days=365),
            monthly_contribution=Decimal("5000"),
        )
        update_goal_progress(db, goal.id, Decimal("25000"), notes="x", user=user)
        progress = compute_goal_progress(goal)
        assert progress.progress_pct == Decimal("25.00")
        assert progress.remaining_amount == Decimal("75000")
        assert progress.months_remaining > ZERO
        # required monthly = remaining / months_remaining
        assert progress.required_monthly_contribution is not None
        assert progress.required_monthly_contribution > ZERO
        assert progress.status == "active"
        assert progress.is_projection is True
        assert "not a guaranteed return" in progress.disclaimer
    finally:
        db.close()


def test_compute_goal_progress_achieved(session_factory, user_factory):
    db = session_factory()
    user = user_factory("goal-achieved@example.com")
    try:
        goal = _make_goal(db, user, target_amount=Decimal("100000"))
        update_goal_progress(db, goal.id, Decimal("100000"), notes="x", user=user)
        progress = compute_goal_progress(goal)
        assert progress.progress_pct == Decimal("100.00")
        assert progress.remaining_amount == ZERO
        assert progress.required_monthly_contribution == ZERO
        assert progress.projected_completion_date is None
    finally:
        db.close()


# ---------------------------------------------------------------------------
# list_goals
# ---------------------------------------------------------------------------


def test_list_goals_owned_only(session_factory, user_factory):
    db = session_factory()
    user_a = user_factory("goal-a@example.com")
    user_b = user_factory("goal-b@example.com")
    try:
        _make_goal(db, user_a, name="Goal A")
        _make_goal(db, user_b, name="Goal B")
        goals_a = list_goals(db, user_a)
        goals_b = list_goals(db, user_b)
        assert len(goals_a) == 1
        assert len(goals_b) == 1
        assert goals_a[0].name == "Goal A"
        assert goals_b[0].name == "Goal B"
    finally:
        db.close()


__all__ = [
    "test_create_goal",
    "test_create_goal_invalid_amount",
    "test_update_goal_progress_marks_achieved",
    "test_update_goal_progress_partial",
    "test_update_goal_progress_rejects_non_positive",
    "test_update_goal_progress_unknown_goal_raises",
    "test_compute_goal_progress",
    "test_compute_goal_progress_achieved",
    "test_list_goals_owned_only",
]
