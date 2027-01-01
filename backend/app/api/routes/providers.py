from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import enforce_csrf, get_current_user, get_db
from app.models.identity import User
from app.schemas.portfolio import (
    DataProviderOut,
    ProviderAccountLinkCreate,
    ProviderAccountLinkOut,
)
from app.services import portfolio as service

router = APIRouter(tags=["providers"], dependencies=[Depends(enforce_csrf)])


@router.get("/providers", response_model=list[DataProviderOut])
def list_providers(
    _user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[DataProviderOut]:
    return [DataProviderOut.model_validate(p) for p in service.list_providers(db)]


@router.get("/provider-account-links", response_model=list[ProviderAccountLinkOut])
def list_provider_account_links(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[ProviderAccountLinkOut]:
    return [
        ProviderAccountLinkOut.model_validate(link)
        for link in service.list_provider_account_links(db, user)
    ]


@router.post(
    "/provider-account-links",
    response_model=ProviderAccountLinkOut,
    status_code=status.HTTP_201_CREATED,
)
def create_provider_account_link(
    data: ProviderAccountLinkCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProviderAccountLinkOut:
    return ProviderAccountLinkOut.model_validate(
        service.create_provider_account_link(db, user, data)
    )


@router.post(
    "/provider-account-links/{link_id}/disable", response_model=ProviderAccountLinkOut
)
def disable_provider_account_link(
    link_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProviderAccountLinkOut:
    return ProviderAccountLinkOut.model_validate(
        service.disable_provider_account_link(db, user, link_id)
    )
