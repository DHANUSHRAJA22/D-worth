"""Pydantic schemas for Card Catcher 2.0 master catalogue and sync sources."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class CatalogueRewardOut(BaseModel):
    category: str | None = None
    rewardType: str | None = None
    ratePct: float | None = None
    monthlyCapRs: float | None = None
    pointValuePaisa: float | None = None
    merchants: list[str] | str | None = None


class CataloguePerkOut(BaseModel):
    perkType: str


class CardCatalogueOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    card_key: str
    issuer: str
    bank_name: str
    card_name: str
    card_type: str
    card_network: str
    tier: str | None = None
    availability: str | None = None
    joining_fee: Decimal | None = None
    annual_fee: Decimal | None = None
    lifetime_free: bool = False
    fee_waiver_spend: Decimal | None = None
    forex_markup_pct: Decimal | None = None
    reward_rate_min_pct: Decimal | None = None
    reward_rate_max_pct: Decimal | None = None
    min_salary_rs: Decimal | None = None
    min_age_years: int | None = None
    max_age_years: int | None = None
    rewards_json: list[dict] = Field(default_factory=list)
    perks_json: list[dict] = Field(default_factory=list)
    image_path: str | None = None
    source_url: str | None = None
    source_provider: str
    source_license: str | None = None
    last_verified: date | None = None
    synced_at: datetime


class CardSyncSourceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    provider_key: str
    provider_name: str
    provider_type: str
    dataset_url: str
    license_name: str | None = None
    auth_required: bool
    last_success_at: datetime | None = None
    last_failed_at: datetime | None = None
    cards_imported: int
    benefits_imported: int
    last_error: str | None = None
    snapshot_as_of: date | None = None


class CatalogueSyncResult(BaseModel):
    provider: str
    cards_upserted: int
    benefits_count: int
    snapshot_as_of: date | None = None
    source_url: str
    license: str


class CatalogueBenefitItemOut(BaseModel):
    id: str
    catalogue_card_id: uuid.UUID
    bank_name: str
    issuer: str
    card_name: str
    card_network: str
    image_path: str | None = None
    offer_type: str
    category: str
    merchant: str | None = None
    rate_pct: float | None = None
    monthly_cap_rs: float | None = None
    point_value_paisa: float | None = None
    title: str
    exclusions: str | None = None
    expiry_label: str = "Ongoing (verify with issuer)"
    source_url: str | None = None
    source_license: str | None = None
    last_verified: date | None = None
    is_owned: bool = False

