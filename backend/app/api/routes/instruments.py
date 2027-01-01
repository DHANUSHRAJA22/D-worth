from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import enforce_csrf, get_current_user, get_db
from app.models.identity import User
from app.schemas.portfolio import (
    InstrumentCreate,
    InstrumentOut,
    InstrumentProviderRefOut,
)
from app.services import portfolio as service

router = APIRouter(
    prefix="/instruments", tags=["instruments"], dependencies=[Depends(enforce_csrf)]
)


@router.get("", response_model=list[InstrumentOut])
def list_instruments(
    _user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[InstrumentOut]:
    return [InstrumentOut.model_validate(i) for i in service.list_instruments(db)]


@router.post("", response_model=InstrumentOut, status_code=status.HTTP_201_CREATED)
def create_instrument(
    data: InstrumentCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InstrumentOut:
    instrument = service.create_manual_instrument(db, user, data)
    return InstrumentOut(
        id=instrument.id,
        asset_class=instrument.asset_class,
        name=instrument.name,
        currency=instrument.currency,
        isin=instrument.isin,
        exchange=instrument.exchange,
        ticker=instrument.ticker,
        metadata=instrument.metadata_,
    )


@router.get("/{instrument_id}", response_model=InstrumentOut)
def get_instrument(
    instrument_id: uuid.UUID,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InstrumentOut:
    return InstrumentOut.model_validate(service.get_instrument(db, instrument_id))


@router.get("/{instrument_id}/provider-refs", response_model=list[InstrumentProviderRefOut])
def get_instrument_provider_refs(
    instrument_id: uuid.UUID,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[InstrumentProviderRefOut]:
    service.get_instrument(db, instrument_id)
    return [
        InstrumentProviderRefOut.model_validate(r)
        for r in service.get_provider_refs_for_instrument(db, instrument_id)
    ]
