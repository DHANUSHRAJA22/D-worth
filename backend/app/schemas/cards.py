"""Pydantic schemas for Card Catcher."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

CardType = Literal["credit", "debit"]
CardNetwork = Literal["visa", "mastercard", "rupay", "amex", "other"]
CardStatus = Literal["active", "inactive"]
OwnershipType = Literal["mine", "friend"]
OfferStatus = Literal["active", "expired"]
CardSort = Literal["recent", "alpha", "bank"]
FinderEligibility = Literal[
    "calculated",
    "verify_eligibility",
    "below_minimum",
    "expired",
]

OFFER_CATEGORIES: tuple[str, ...] = (
    "Online Shopping",
    "Food Delivery",
    "Dining",
    "Travel",
    "Flights",
    "Hotels",
    "Fuel",
    "Movies",
    "Entertainment",
    "Electronics",
    "Grocery",
    "Recharge & Bills",
    "Cashback",
    "Airport Lounge",
    "Railway Lounge",
    "Reward Points",
    "Other",
)


def _clean_optional_str(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


class CardBase(BaseModel):
    bank_name: str = Field(min_length=1, max_length=120)
    card_name: str = Field(min_length=1, max_length=160)
    card_type: CardType
    card_network: CardNetwork
    card_image_path: str | None = Field(default=None, max_length=255)
    last_four: str | None = Field(default=None, max_length=4)
    color_theme: str | None = Field(default=None, max_length=32)
    status: CardStatus = "active"
    owner_name: str = Field(min_length=1, max_length=120)
    ownership_type: OwnershipType = "mine"
    joining_fee: Decimal | None = Field(default=None, ge=0)
    annual_fee: Decimal | None = Field(default=None, ge=0)
    renewal_fee: Decimal | None = Field(default=None, ge=0)
    statement_day: int | None = Field(default=None, ge=1, le=31)
    due_day: int | None = Field(default=None, ge=1, le=31)
    outstanding_amount: Decimal | None = Field(default=None, ge=0)
    minimum_due_amount: Decimal | None = Field(default=None, ge=0)
    category: str | None = Field(default=None, max_length=80)
    notes: str | None = None
    catalogue_card_id: uuid.UUID | None = None

    @field_validator("bank_name", "card_name", "owner_name")
    @classmethod
    def _strip_required(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Field cannot be blank")
        return s

    @field_validator("last_four")
    @classmethod
    def _validate_last_four(cls, v: str | None) -> str | None:
        s = _clean_optional_str(v)
        if s is None:
            return None
        if len(s) != 4 or not s.isdigit():
            raise ValueError("last_four must be exactly 4 digits")
        return s

    @field_validator("card_image_path")
    @classmethod
    def _validate_image_path(cls, v: str | None) -> str | None:
        s = _clean_optional_str(v)
        if s is None:
            return None
        if not s.startswith("/images/cards/") or ".." in s:
            raise ValueError("card_image_path must be a local /images/cards/ asset")
        return s

    @field_validator("color_theme", "category", "notes")
    @classmethod
    def _strip_optional(cls, v: str | None) -> str | None:
        return _clean_optional_str(v)


class CardCreate(CardBase):
    pass


class CardUpdate(BaseModel):
    bank_name: str | None = Field(default=None, min_length=1, max_length=120)
    card_name: str | None = Field(default=None, min_length=1, max_length=160)
    card_type: CardType | None = None
    card_network: CardNetwork | None = None
    card_image_path: str | None = Field(default=None, max_length=255)
    last_four: str | None = Field(default=None, max_length=4)
    color_theme: str | None = Field(default=None, max_length=32)
    status: CardStatus | None = None
    owner_name: str | None = Field(default=None, min_length=1, max_length=120)
    ownership_type: OwnershipType | None = None
    joining_fee: Decimal | None = Field(default=None, ge=0)
    annual_fee: Decimal | None = Field(default=None, ge=0)
    renewal_fee: Decimal | None = Field(default=None, ge=0)
    statement_day: int | None = Field(default=None, ge=1, le=31)
    due_day: int | None = Field(default=None, ge=1, le=31)
    outstanding_amount: Decimal | None = Field(default=None, ge=0)
    minimum_due_amount: Decimal | None = Field(default=None, ge=0)
    category: str | None = Field(default=None, max_length=80)
    notes: str | None = None
    catalogue_card_id: uuid.UUID | None = None

    @field_validator("last_four")
    @classmethod
    def _validate_last_four(cls, v: str | None) -> str | None:
        s = _clean_optional_str(v)
        if s is None:
            return None
        if len(s) != 4 or not s.isdigit():
            raise ValueError("last_four must be exactly 4 digits")
        return s

    @field_validator("card_image_path")
    @classmethod
    def _validate_image_path(cls, v: str | None) -> str | None:
        s = _clean_optional_str(v)
        if s is None:
            return None
        if not s.startswith("/images/cards/") or ".." in s:
            raise ValueError("card_image_path must be a local /images/cards/ asset")
        return s


class CardOfferSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    category: str
    status: OfferStatus
    discount_percent: Decimal | None = None
    flat_discount_amount: Decimal | None = None
    cashback_percent: Decimal | None = None
    max_benefit_amount: Decimal | None = None
    min_transaction_amount: Decimal | None = None
    usage_cap: str | None = None
    eligible_platforms: str | None = None
    valid_from: date | None = None
    valid_until: date | None = None


class CardLinkedSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    bank_name: str
    card_name: str
    card_type: CardType
    card_network: CardNetwork
    owner_name: str
    ownership_type: OwnershipType
    card_image_path: str | None = None
    last_four: str | None = None
    status: CardStatus


class CardOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    bank_name: str
    card_name: str
    card_type: CardType
    card_network: CardNetwork
    card_image_path: str | None = None
    last_four: str | None = None
    color_theme: str | None = None
    status: CardStatus
    owner_name: str
    ownership_type: OwnershipType
    joining_fee: Decimal | None = None
    annual_fee: Decimal | None = None
    renewal_fee: Decimal | None = None
    statement_day: int | None = None
    due_day: int | None = None
    outstanding_amount: Decimal | None = None
    minimum_due_amount: Decimal | None = None
    category: str | None = None
    notes: str | None = None
    catalogue_card_id: uuid.UUID | None = None
    offer_count: int = 0
    benefit_count: int = 0
    total_offers_count: int = 0
    created_at: datetime
    updated_at: datetime


class CardOfferOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    category: str
    description: str | None = None
    discount_percent: Decimal | None = None
    flat_discount_amount: Decimal | None = None
    cashback_percent: Decimal | None = None
    max_benefit_amount: Decimal | None = None
    min_transaction_amount: Decimal | None = None
    usage_cap: str | None = None
    eligible_platforms: str | None = None
    valid_from: date | None = None
    valid_until: date | None = None
    terms: str | None = None
    status: OfferStatus
    notes: str | None = None
    cards: list[CardLinkedSummary] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class CardDetailOut(CardOut):
    offers: list[CardOfferOut] = Field(default_factory=list)


class CardOfferBase(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    category: str = Field(min_length=1, max_length=48)
    description: str | None = None
    discount_percent: Decimal | None = Field(default=None, ge=0, le=100)
    flat_discount_amount: Decimal | None = Field(default=None, ge=0)
    cashback_percent: Decimal | None = Field(default=None, ge=0, le=100)
    max_benefit_amount: Decimal | None = Field(default=None, ge=0)
    min_transaction_amount: Decimal | None = Field(default=None, ge=0)
    usage_cap: str | None = Field(default=None, max_length=120)
    eligible_platforms: str | None = None
    valid_from: date | None = None
    valid_until: date | None = None
    terms: str | None = None
    status: OfferStatus = "active"
    notes: str | None = None
    card_ids: list[uuid.UUID] = Field(default_factory=list)

    @field_validator("title", "category")
    @classmethod
    def _strip_required(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Field cannot be blank")
        return s

    @field_validator(
        "description", "usage_cap", "eligible_platforms", "terms", "notes"
    )
    @classmethod
    def _strip_optional(cls, v: str | None) -> str | None:
        return _clean_optional_str(v)


class CardOfferCreate(CardOfferBase):
    pass


class CardOfferUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    category: str | None = Field(default=None, min_length=1, max_length=48)
    description: str | None = None
    discount_percent: Decimal | None = Field(default=None, ge=0, le=100)
    flat_discount_amount: Decimal | None = Field(default=None, ge=0)
    cashback_percent: Decimal | None = Field(default=None, ge=0, le=100)
    max_benefit_amount: Decimal | None = Field(default=None, ge=0)
    min_transaction_amount: Decimal | None = Field(default=None, ge=0)
    usage_cap: str | None = Field(default=None, max_length=120)
    eligible_platforms: str | None = None
    valid_from: date | None = None
    valid_until: date | None = None
    terms: str | None = None
    status: OfferStatus | None = None
    notes: str | None = None
    card_ids: list[uuid.UUID] | None = None


class CardSummaryOut(BaseModel):
    total_cards: int
    credit_cards: int
    debit_cards: int
    owner_count: int
    active_offers: int
    catalogue_benefits_count: int = 0
    total_benefits_and_offers: int = 0
    banks: list[str]
    owners: list[str]


class OwnerDirectoryEntry(BaseModel):
    owner_name: str
    ownership_type: OwnershipType
    card_count: int
    offer_count: int
    cards: list[CardDetailOut]


class CardFinderRequest(BaseModel):
    category: str | None = Field(default=None, max_length=48)
    merchant: str | None = Field(default=None, max_length=120)
    amount: Decimal = Field(gt=0)


class CardFinderResult(BaseModel):
    card: CardLinkedSummary
    offer: CardOfferSummary
    eligibility: FinderEligibility
    expected_benefit: Decimal | None = None
    reason: str
    description: str | None = None
    terms: str | None = None
    source: Literal["manual_offer", "catalogue_benefit"] = "manual_offer"


class CardFinderResponse(BaseModel):
    amount: Decimal
    category: str | None = None
    merchant: str | None = None
    results: list[CardFinderResult]


class SampleLoadResponse(BaseModel):
    cards_created: int
    offers_created: int
    message: str
