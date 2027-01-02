"""Card Catcher 2.0 master catalogue sync (CardAdvisor CC BY 4.0) & search."""

from __future__ import annotations

import logging
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation

import httpx
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.cards import BankCard, CardCatalogue, CardSyncSource
from app.schemas.card_catalogue import (
    CardCatalogueOut,
    CardSyncSourceOut,
    CatalogueBenefitItemOut,
    CatalogueSyncResult,
)

logger = logging.getLogger("dworth.card_catalogue")

CARDADVISOR_DATASET_URL = "https://cardadvisor.in/data/cards.json"
CARDADVISOR_PROVIDER_KEY = "cardadvisor"

ISSUER_DISPLAY_NAMES: dict[str, str] = {
    "HDFC": "HDFC Bank",
    "ICICI": "ICICI Bank",
    "SBI": "SBI Card",
    "AXIS": "Axis Bank",
    "KOTAK": "Kotak Mahindra Bank",
    "IDFC": "IDFC FIRST Bank",
    "INDUSIND": "IndusInd Bank",
    "FEDERAL": "Federal Bank",
    "YES": "Yes Bank",
    "AU": "AU Small Finance Bank",
    "HSBC": "HSBC",
    "RBL": "RBL Bank",
    "AMEX": "American Express",
    "ONECARD": "OneCard",
    "SLICE": "Slice",
    "SC": "Standard Chartered",
    "BOB": "Bank of Baroda",
    "CANARA": "Canara Bank",
    "PNB": "Punjab National Bank",
    "UNION": "Union Bank of India",
    "INDIAN": "Indian Bank",
    "BANDHAN": "Bandhan Bank",
    "UNITY": "Unity Small Finance Bank",
    "IOB": "Indian Overseas Bank",
    "CUB": "City Union Bank",
    "CSB": "CSB Bank",
    "SBM": "SBM Bank India",
    "UTKARSH": "Utkarsh Small Finance Bank",
}

ISSUER_IMAGE_SLUGS: dict[str, str] = {
    "HDFC": "hdfc",
    "ICICI": "icici",
    "SBI": "sbi",
    "AXIS": "axis",
    "KOTAK": "kotak",
    "IDFC": "idfc",
    "INDUSIND": "indusind",
    "FEDERAL": "federal",
    "YES": "yesbank",
    "AU": "au",
    "HSBC": "hsbc",
    "RBL": "rbl",
    "AMEX": "amex",
    "ONECARD": "onecard",
    "SLICE": "slice",
}


def _to_decimal(value: object) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def _to_date(value: object) -> date | None:
    if not value or not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def _normalize_network(raw: str | None) -> str:
    n = (raw or "").strip().lower()
    if n in ("visa", "mastercard", "rupay", "amex"):
        return n
    return "other"


def _resolve_local_image(issuer: str, card_name: str) -> str:
    iss = issuer.strip().upper()
    name_l = card_name.lower()
    if iss == "HDFC" and "millennia" in name_l:
        return "/images/cards/hdfc/millennia.svg"
    slug = ISSUER_IMAGE_SLUGS.get(iss)
    if slug:
        return f"/images/cards/{slug}/default.svg"
    return "/images/cards/fallback/default.svg"


def _get_or_create_sync_source(db: Session) -> CardSyncSource:
    source = (
        db.execute(
            select(CardSyncSource).where(
                CardSyncSource.provider_key == CARDADVISOR_PROVIDER_KEY
            )
        )
        .scalars()
        .first()
    )
    if source is None:
        source = CardSyncSource(
            provider_key=CARDADVISOR_PROVIDER_KEY,
            provider_name="CardAdvisor Open Dataset",
            provider_type="bulk_json",
            dataset_url=CARDADVISOR_DATASET_URL,
            license_name="CC BY 4.0",
            auth_required=False,
        )
        db.add(source)
        db.flush()
    return source


def sync_cardadvisor_catalogue(db: Session) -> CatalogueSyncResult:
    """Fetch CardAdvisor CC BY 4.0 bulk dataset and upsert into card_catalogue."""
    source = _get_or_create_sync_source(db)
    now = datetime.now(timezone.utc)
    try:
        with httpx.Client(timeout=25.0, follow_redirects=True) as client:
            response = client.get(CARDADVISOR_DATASET_URL)
            response.raise_for_status()
            payload = response.json()
    except Exception as exc:
        source.last_failed_at = now
        source.last_error = str(exc)[:500]
        db.commit()
        logger.warning("CardAdvisor sync failed: %s", exc)
        raise AppError(
            502,
            "catalogue_sync_failed",
            f"Unable to fetch CardAdvisor dataset: {exc}",
        ) from exc

    cards_data = payload.get("cards") or []
    snapshot_as_of = _to_date(payload.get("asOf"))
    license_name = str(payload.get("license") or "CC BY 4.0")

    existing_rows = db.execute(select(CardCatalogue)).scalars().all()
    existing_by_key = {row.card_key: row for row in existing_rows}

    upserted = 0
    total_benefits = 0

    for item in cards_data:
        card_key = str(item.get("cardKey") or "").strip()
        name = str(item.get("name") or "").strip()
        if not card_key or not name:
            continue

        issuer = str(item.get("issuer") or "OTHER").strip().upper()
        bank_name = ISSUER_DISPLAY_NAMES.get(issuer, issuer.title())
        network = _normalize_network(item.get("network"))
        rewards = item.get("rewards") if isinstance(item.get("rewards"), list) else []
        perks = item.get("perks") if isinstance(item.get("perks"), list) else []
        total_benefits += len(rewards) + len(perks)

        row = existing_by_key.get(card_key)
        if row is None:
            row = CardCatalogue(
                card_key=card_key,
                issuer=issuer,
                bank_name=bank_name,
                card_name=name,
                card_type="credit",
                card_network=network,
            )
            db.add(row)
            existing_by_key[card_key] = row

        row.issuer = issuer
        row.bank_name = bank_name
        row.card_name = name
        row.card_type = "credit"
        row.card_network = network
        row.tier = item.get("tier")
        row.availability = item.get("availability")
        row.joining_fee = _to_decimal(item.get("joiningFeeRs"))
        row.annual_fee = _to_decimal(item.get("annualFeeRs"))
        row.lifetime_free = bool(item.get("lifetimeFree", False))
        row.fee_waiver_spend = _to_decimal(item.get("feeWaiverSpendRs"))
        row.forex_markup_pct = _to_decimal(item.get("forexMarkupPct"))
        row.reward_rate_min_pct = _to_decimal(item.get("rewardRateMinPct"))
        row.reward_rate_max_pct = _to_decimal(item.get("rewardRateMaxPct"))
        row.min_salary_rs = _to_decimal(item.get("minSalaryRs"))
        row.min_age_years = item.get("minAgeYears")
        row.max_age_years = item.get("maxAgeYears")
        row.rewards_json = rewards
        row.perks_json = perks
        row.image_path = _resolve_local_image(issuer, name)
        row.source_url = item.get("url")
        row.source_provider = CARDADVISOR_PROVIDER_KEY
        row.source_license = license_name
        row.last_verified = _to_date(item.get("lastVerified"))
        row.synced_at = now
        upserted += 1

    source.last_success_at = now
    source.cards_imported = upserted
    source.benefits_imported = total_benefits
    source.snapshot_as_of = snapshot_as_of
    source.last_error = None
    db.commit()

    return CatalogueSyncResult(
        provider=CARDADVISOR_PROVIDER_KEY,
        cards_upserted=upserted,
        benefits_count=total_benefits,
        snapshot_as_of=snapshot_as_of,
        source_url=CARDADVISOR_DATASET_URL,
        license=license_name,
    )


def search_catalogue(
    db: Session,
    *,
    q: str | None = None,
    issuer: str | None = None,
    network: str | None = None,
    limit: int = 25,
) -> list[CardCatalogueOut]:
    stmt = select(CardCatalogue)
    if q and q.strip():
        term = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                CardCatalogue.card_name.ilike(term),
                CardCatalogue.bank_name.ilike(term),
                CardCatalogue.issuer.ilike(term),
                CardCatalogue.card_key.ilike(term),
                CardCatalogue.card_network.ilike(term),
                CardCatalogue.tier.ilike(term),
            )
        )
    if issuer and issuer.strip():
        stmt = stmt.where(
            func.upper(CardCatalogue.issuer) == issuer.strip().upper()
        )
    if network and network.strip():
        stmt = stmt.where(
            func.lower(CardCatalogue.card_network) == network.strip().lower()
        )
    stmt = stmt.order_by(
        func.lower(CardCatalogue.bank_name).asc(),
        func.lower(CardCatalogue.card_name).asc(),
    ).limit(min(max(limit, 1), 100))
    rows = db.execute(stmt).scalars().all()
    return [CardCatalogueOut.model_validate(r) for r in rows]


def get_catalogue_card(db: Session, catalogue_id: uuid.UUID) -> CardCatalogueOut:
    row = (
        db.execute(select(CardCatalogue).where(CardCatalogue.id == catalogue_id))
        .scalars()
        .first()
    )
    if row is None:
        raise AppError(404, "not_found", "Catalogue card not found")
    return CardCatalogueOut.model_validate(row)


def list_sync_sources(db: Session) -> list[CardSyncSourceOut]:
    rows = (
        db.execute(
            select(CardSyncSource).order_by(CardSyncSource.provider_name.asc())
        )
        .scalars()
        .all()
    )
    return [CardSyncSourceOut.model_validate(r) for r in rows]


def _humanize_category(raw: str | None) -> str:
    if not raw:
        return "General"
    cleaned = raw.replace("_", " ").strip().title()
    mapping = {
        "Default": "All spends",
        "Food Delivery": "Food delivery",
        "Online Shopping": "Online shopping",
        "Utility": "Recharge & bills",
        "Utilities": "Recharge & bills",
        "Entertainment": "Movies & entertainment",
        "Ott Subscriptions": "OTT subscriptions",
        "Ott": "OTT",
    }
    return mapping.get(cleaned, cleaned.replace("Ott ", "OTT ").replace("Upi ", "UPI ").replace("Emi ", "EMI "))


def _humanize_reward_type(raw: str | None) -> str:
    if not raw:
        return "Benefit"
    label = raw.replace("_", " ").strip().lower().capitalize()
    return label.replace("ott", "OTT").replace("upi", "UPI").replace("emi", "EMI")


def list_catalogue_benefits(
    db: Session,
    user_id: uuid.UUID,
    *,
    q: str | None = None,
    category: str | None = None,
    owned_only: bool = False,
    limit: int = 60,
) -> list[CatalogueBenefitItemOut]:
    """Return normalized permanent card benefits from the local CardAdvisor cache."""
    owned_ids = set(
        db.execute(
            select(BankCard.catalogue_card_id).where(
                BankCard.user_id == user_id,
                BankCard.catalogue_card_id.is_not(None),
            )
        )
        .scalars()
        .all()
    )

    stmt = select(CardCatalogue)
    if owned_only:
        if not owned_ids:
            return []
        stmt = stmt.where(CardCatalogue.id.in_(list(owned_ids)))
    stmt = stmt.order_by(
        func.lower(CardCatalogue.bank_name).asc(),
        func.lower(CardCatalogue.card_name).asc(),
    )
    cards = db.execute(stmt).scalars().all()

    q_l = q.strip().lower() if q and q.strip() else None
    cat_l = category.strip().lower() if category and category.strip() else None
    results: list[CatalogueBenefitItemOut] = []

    for card in cards:
        is_owned = card.id in owned_ids
        rewards = card.rewards_json if isinstance(card.rewards_json, list) else []
        for idx, r in enumerate(rewards):
            raw_cat = str(r.get("category") or "DEFAULT")
            cat_label = _humanize_category(raw_cat)
            offer_type = _humanize_reward_type(r.get("rewardType"))
            merchants_raw = r.get("merchants")
            if isinstance(merchants_raw, list):
                merchant = ", ".join(str(m) for m in merchants_raw if m) or None
            elif isinstance(merchants_raw, str) and merchants_raw.strip():
                merchant = merchants_raw.strip()
            else:
                merchant = None

            rate_pct = r.get("ratePct")
            rate_val = float(rate_pct) if isinstance(rate_pct, (int, float)) else None
            cap_rs = r.get("monthlyCapRs")
            cap_val = float(cap_rs) if isinstance(cap_rs, (int, float)) else None
            pv = r.get("pointValuePaisa")
            pv_val = float(pv) if isinstance(pv, (int, float)) else None

            if rate_val is not None:
                title = f"{rate_val:g}% {offer_type} on {merchant or cat_label}"
            else:
                title = f"{offer_type} on {merchant or cat_label}"

            haystack = " ".join(
                filter(None, [card.bank_name, card.card_name, cat_label, offer_type, merchant, title])
            ).lower()
            if q_l and q_l not in haystack:
                continue
            if cat_l and cat_l not in cat_label.lower() and cat_l not in raw_cat.lower():
                continue

            results.append(
                CatalogueBenefitItemOut(
                    id=f"{card.id}-r-{idx}",
                    catalogue_card_id=card.id,
                    bank_name=card.bank_name,
                    issuer=card.issuer,
                    card_name=card.card_name,
                    card_network=card.card_network,
                    image_path=card.image_path,
                    offer_type=offer_type,
                    category=cat_label,
                    merchant=merchant,
                    rate_pct=rate_val,
                    monthly_cap_rs=cap_val,
                    point_value_paisa=pv_val,
                    title=title,
                    exclusions="Issuer MCC, wallet/rent/fuel/govt exclusions and monthly caps may apply. Verify official T&Cs.",
                    expiry_label="Ongoing (issuer-stated)",
                    source_url=card.source_url,
                    source_license=card.source_license,
                    last_verified=card.last_verified,
                    is_owned=is_owned,
                )
            )

        perks = card.perks_json if isinstance(card.perks_json, list) else []
        for idx, p in enumerate(perks):
            perk_raw = str(p.get("perkType") or "PERK")
            perk_label = _humanize_reward_type(perk_raw)
            title = f"{perk_label} — {card.card_name}"
            haystack = " ".join([card.bank_name, card.card_name, perk_label, title]).lower()
            if q_l and q_l not in haystack:
                continue
            if cat_l and cat_l not in perk_label.lower() and cat_l not in perk_raw.lower():
                continue

            results.append(
                CatalogueBenefitItemOut(
                    id=f"{card.id}-p-{idx}",
                    catalogue_card_id=card.id,
                    bank_name=card.bank_name,
                    issuer=card.issuer,
                    card_name=card.card_name,
                    card_network=card.card_network,
                    image_path=card.image_path,
                    offer_type="Card Perk",
                    category=perk_label,
                    merchant=None,
                    rate_pct=None,
                    monthly_cap_rs=None,
                    point_value_paisa=None,
                    title=title,
                    exclusions="Spend-based eligibility, quarterly visit limits, or registration may be required.",
                    expiry_label="Ongoing (issuer-stated)",
                    source_url=card.source_url,
                    source_license=card.source_license,
                    last_verified=card.last_verified,
                    is_owned=is_owned,
                )
            )

    results.sort(key=lambda x: (not x.is_owned, -(x.rate_pct or 0), x.bank_name.lower()))
    return results[: min(max(limit, 1), 200)]
