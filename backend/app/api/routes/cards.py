"""API routes for Card Catcher."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, enforce_csrf, get_current_user, get_db
from app.models.identity import User
from app.schemas.cards import (
    CardCreate,
    CardDetailOut,
    CardFinderRequest,
    CardFinderResponse,
    CardOfferCreate,
    CardOfferOut,
    CardOfferUpdate,
    CardOut,
    CardSummaryOut,
    CardUpdate,
    OwnerDirectoryEntry,
    SampleLoadResponse,
)
from app.services import card_catalogue as catalogue_service
from app.services import cards as cards_service
from app.schemas.card_catalogue import (
    CardCatalogueOut,
    CardSyncSourceOut,
    CatalogueBenefitItemOut,
    CatalogueSyncResult,
)

router = APIRouter(prefix="/cards", tags=["card-catcher"])
offers_router = APIRouter(prefix="/card-offers", tags=["card-catcher"])


@router.get("/summary", response_model=CardSummaryOut)
def get_card_summary(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CardSummaryOut:
    return cards_service.get_summary(db, user.id)


@router.get("/catalogue/search", response_model=list[CardCatalogueOut])
def search_card_catalogue(
    q: str | None = Query(default=None),
    issuer: str | None = Query(default=None),
    network: str | None = Query(default=None),
    limit: int = Query(default=25, ge=1, le=100),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CardCatalogueOut]:
    return catalogue_service.search_catalogue(
        db, q=q, issuer=issuer, network=network, limit=limit
    )


@router.get("/catalogue/sources", response_model=list[CardSyncSourceOut])
def list_catalogue_sources(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CardSyncSourceOut]:
    return catalogue_service.list_sync_sources(db)


@router.get("/catalogue/benefits", response_model=list[CatalogueBenefitItemOut])
def list_catalogue_benefits(
    q: str | None = Query(default=None),
    category: str | None = Query(default=None),
    owned_only: bool = Query(default=False),
    limit: int = Query(default=60, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CatalogueBenefitItemOut]:
    return catalogue_service.list_catalogue_benefits(
        db, user.id, q=q, category=category, owned_only=owned_only, limit=limit
    )


@router.post("/catalogue/sync", response_model=CatalogueSyncResult)
def sync_card_catalogue(
    _ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> CatalogueSyncResult:
    return catalogue_service.sync_cardadvisor_catalogue(db)


@router.get("/catalogue/{catalogue_id}", response_model=CardCatalogueOut)
def get_catalogue_card_detail(
    catalogue_id: uuid.UUID,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CardCatalogueOut:
    return catalogue_service.get_catalogue_card(db, catalogue_id)


@router.get("", response_model=list[CardOut])
def list_cards(
    search: str | None = Query(default=None),
    card_type: str | None = Query(default=None),
    bank_name: str | None = Query(default=None),
    card_network: str | None = Query(default=None),
    owner_name: str | None = Query(default=None),
    ownership_type: str | None = Query(default=None),
    card_status: str | None = Query(default=None, alias="status"),
    sort: str = Query(default="recent"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CardOut]:
    return cards_service.list_cards(
        db,
        user.id,
        search=search,
        card_type=card_type,
        bank_name=bank_name,
        card_network=card_network,
        owner_name=owner_name,
        ownership_type=ownership_type,
        status=card_status,
        sort=sort,
    )


@router.get("/owners", response_model=list[OwnerDirectoryEntry])
def list_card_owners(
    ownership_type: str | None = Query(default=None),
    search: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[OwnerDirectoryEntry]:
    return cards_service.list_owner_directory(
        db, user.id, ownership_type=ownership_type, search=search
    )


@router.post("/finder", response_model=CardFinderResponse)
def find_best_card(
    payload: CardFinderRequest,
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> CardFinderResponse:
    return cards_service.find_best_cards(db, ctx.user.id, payload)


@router.post("/sample", response_model=SampleLoadResponse)
def load_sample_cards(
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> SampleLoadResponse:
    return cards_service.load_sample_data(db, ctx.user.id)


@router.post("", response_model=CardOut, status_code=status.HTTP_201_CREATED)
def create_card(
    payload: CardCreate,
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> CardOut:
    return cards_service.create_card(db, ctx.user.id, payload)


@router.get("/{card_id}", response_model=CardDetailOut)
def get_card(
    card_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CardDetailOut:
    return cards_service.get_card_detail(db, user.id, card_id)


@router.patch("/{card_id}", response_model=CardOut)
def update_card(
    card_id: uuid.UUID,
    payload: CardUpdate,
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> CardOut:
    return cards_service.update_card(db, ctx.user.id, card_id, payload)


@router.delete("/{card_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_card(
    card_id: uuid.UUID,
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> Response:
    cards_service.delete_card(db, ctx.user.id, card_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@offers_router.get("", response_model=list[CardOfferOut])
def list_offers(
    search: str | None = Query(default=None),
    category: str | None = Query(default=None),
    offer_status: str | None = Query(default=None, alias="status"),
    card_id: uuid.UUID | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CardOfferOut]:
    return cards_service.list_offers(
        db,
        user.id,
        search=search,
        category=category,
        status=offer_status,
        card_id=card_id,
    )


@offers_router.post(
    "", response_model=CardOfferOut, status_code=status.HTTP_201_CREATED
)
def create_offer(
    payload: CardOfferCreate,
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> CardOfferOut:
    return cards_service.create_offer(db, ctx.user.id, payload)


@offers_router.patch("/{offer_id}", response_model=CardOfferOut)
def update_offer(
    offer_id: uuid.UUID,
    payload: CardOfferUpdate,
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> CardOfferOut:
    return cards_service.update_offer(db, ctx.user.id, offer_id, payload)


@offers_router.delete("/{offer_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_offer(
    offer_id: uuid.UUID,
    ctx: AuthContext = Depends(enforce_csrf),
    db: Session = Depends(get_db),
) -> Response:
    cards_service.delete_offer(db, ctx.user.id, offer_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
