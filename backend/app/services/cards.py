"""Business logic for Card Catcher: cards, offers, circle directory and finder."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.errors import AppError
from app.models.cards import BankCard, CardCatalogue, CardOffer, CardOfferLink
from app.schemas.cards import (
    CardCreate,
    CardDetailOut,
    CardFinderRequest,
    CardFinderResponse,
    CardFinderResult,
    CardLinkedSummary,
    CardOfferCreate,
    CardOfferOut,
    CardOfferSummary,
    CardOfferUpdate,
    CardOut,
    CardSummaryOut,
    CardUpdate,
    OwnerDirectoryEntry,
    SampleLoadResponse,
)

TWO_DP = Decimal("0.01")


def _q2(value: Decimal) -> Decimal:
    return value.quantize(TWO_DP, rounding=ROUND_HALF_UP)


def _offer_to_out(offer: CardOffer) -> CardOfferOut:
    cards = [
        CardLinkedSummary.model_validate(link.card)
        for link in sorted(
            offer.card_links,
            key=lambda l: (l.card.bank_name.lower(), l.card.card_name.lower()),
        )
        if link.card is not None
    ]
    return CardOfferOut(
        id=offer.id,
        title=offer.title,
        category=offer.category,
        description=offer.description,
        discount_percent=offer.discount_percent,
        flat_discount_amount=offer.flat_discount_amount,
        cashback_percent=offer.cashback_percent,
        max_benefit_amount=offer.max_benefit_amount,
        min_transaction_amount=offer.min_transaction_amount,
        usage_cap=offer.usage_cap,
        eligible_platforms=offer.eligible_platforms,
        valid_from=offer.valid_from,
        valid_until=offer.valid_until,
        terms=offer.terms,
        status=offer.status,  # type: ignore[arg-type]
        notes=offer.notes,
        cards=cards,
        created_at=offer.created_at,
        updated_at=offer.updated_at,
    )


def _card_to_out(
    card: BankCard, offer_count: int, benefit_count: int = 0
) -> CardOut:
    return CardOut(
        id=card.id,
        bank_name=card.bank_name,
        card_name=card.card_name,
        card_type=card.card_type,  # type: ignore[arg-type]
        card_network=card.card_network,  # type: ignore[arg-type]
        card_image_path=card.card_image_path,
        last_four=card.last_four,
        color_theme=card.color_theme,
        status=card.status,  # type: ignore[arg-type]
        owner_name=card.owner_name,
        ownership_type=card.ownership_type,  # type: ignore[arg-type]
        joining_fee=card.joining_fee,
        annual_fee=card.annual_fee,
        renewal_fee=card.renewal_fee,
        statement_day=card.statement_day,
        due_day=card.due_day,
        outstanding_amount=card.outstanding_amount,
        minimum_due_amount=card.minimum_due_amount,
        category=card.category,
        notes=card.notes,
        catalogue_card_id=card.catalogue_card_id,
        offer_count=offer_count,
        benefit_count=benefit_count,
        total_offers_count=offer_count + benefit_count,
        created_at=card.created_at,
        updated_at=card.updated_at,
    )


def _catalogue_benefit_counts(
    db: Session, catalogue_ids: list[uuid.UUID]
) -> dict[uuid.UUID, int]:
    unique_ids = list({cid for cid in catalogue_ids if cid is not None})
    if not unique_ids:
        return {}
    rows = (
        db.execute(
            select(CardCatalogue).where(CardCatalogue.id.in_(unique_ids))
        )
        .scalars()
        .all()
    )
    counts: dict[uuid.UUID, int] = {}
    for row in rows:
        rewards_n = len(row.rewards_json) if isinstance(row.rewards_json, list) else 0
        perks_n = len(row.perks_json) if isinstance(row.perks_json, list) else 0
        counts[row.id] = rewards_n + perks_n
    return counts


def _get_card_or_404(db: Session, user_id: uuid.UUID, card_id: uuid.UUID) -> BankCard:
    card = (
        db.execute(
            select(BankCard)
            .where(BankCard.id == card_id, BankCard.user_id == user_id)
            .options(
                selectinload(BankCard.offer_links)
                .selectinload(CardOfferLink.offer)
                .selectinload(CardOffer.card_links)
                .selectinload(CardOfferLink.card)
            )
        )
        .scalars()
        .first()
    )
    if card is None:
        raise AppError(404, "not_found", "Card not found")
    return card


def _get_offer_or_404(
    db: Session, user_id: uuid.UUID, offer_id: uuid.UUID
) -> CardOffer:
    offer = (
        db.execute(
            select(CardOffer)
            .where(CardOffer.id == offer_id, CardOffer.user_id == user_id)
            .options(
                selectinload(CardOffer.card_links).selectinload(CardOfferLink.card)
            )
        )
        .scalars()
        .first()
    )
    if offer is None:
        raise AppError(404, "not_found", "Offer not found")
    return offer


def _validate_user_card_ids(
    db: Session, user_id: uuid.UUID, card_ids: list[uuid.UUID]
) -> list[uuid.UUID]:
    if not card_ids:
        return []
    unique_ids = list(dict.fromkeys(card_ids))
    rows = (
        db.execute(
            select(BankCard.id).where(
                BankCard.user_id == user_id, BankCard.id.in_(unique_ids)
            )
        )
        .scalars()
        .all()
    )
    found = set(rows)
    missing = [str(cid) for cid in unique_ids if cid not in found]
    if missing:
        raise AppError(
            400, "invalid_card_ids", f"Unknown card IDs: {', '.join(missing)}"
        )
    return unique_ids


def get_summary(db: Session, user_id: uuid.UUID) -> CardSummaryOut:
    cards = (
        db.execute(select(BankCard).where(BankCard.user_id == user_id))
        .scalars()
        .all()
    )
    today = date.today()
    offers = (
        db.execute(
            select(CardOffer).where(
                CardOffer.user_id == user_id, CardOffer.status == "active"
            )
        )
        .scalars()
        .all()
    )
    active_offers = sum(
        1 for o in offers if o.valid_until is None or o.valid_until >= today
    )
    benefit_counts = _catalogue_benefit_counts(
        db, [c.catalogue_card_id for c in cards if c.catalogue_card_id is not None]
    )
    total_cat_benefits = sum(
        benefit_counts.get(c.catalogue_card_id, 0)
        for c in cards
        if c.catalogue_card_id is not None
    )
    banks = sorted({c.bank_name for c in cards}, key=str.lower)
    owners = sorted({c.owner_name for c in cards}, key=str.lower)
    return CardSummaryOut(
        total_cards=len(cards),
        credit_cards=sum(1 for c in cards if c.card_type == "credit"),
        debit_cards=sum(1 for c in cards if c.card_type == "debit"),
        owner_count=len(owners),
        active_offers=active_offers,
        catalogue_benefits_count=total_cat_benefits,
        total_benefits_and_offers=active_offers + total_cat_benefits,
        banks=banks,
        owners=owners,
    )


def list_cards(
    db: Session,
    user_id: uuid.UUID,
    *,
    search: str | None = None,
    card_type: str | None = None,
    bank_name: str | None = None,
    card_network: str | None = None,
    owner_name: str | None = None,
    ownership_type: str | None = None,
    status: str | None = None,
    sort: str = "recent",
) -> list[CardOut]:
    stmt = select(BankCard).where(BankCard.user_id == user_id)
    if search and search.strip():
        term = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                BankCard.bank_name.ilike(term),
                BankCard.card_name.ilike(term),
                BankCard.owner_name.ilike(term),
            )
        )
    if card_type:
        stmt = stmt.where(BankCard.card_type == card_type)
    if bank_name:
        stmt = stmt.where(func.lower(BankCard.bank_name) == bank_name.strip().lower())
    if card_network:
        stmt = stmt.where(BankCard.card_network == card_network)
    if owner_name:
        stmt = stmt.where(
            func.lower(BankCard.owner_name) == owner_name.strip().lower()
        )
    if ownership_type:
        stmt = stmt.where(BankCard.ownership_type == ownership_type)
    if status:
        stmt = stmt.where(BankCard.status == status)

    if sort == "alpha":
        stmt = stmt.order_by(
            func.lower(BankCard.card_name).asc(), func.lower(BankCard.bank_name).asc()
        )
    elif sort == "bank":
        stmt = stmt.order_by(
            func.lower(BankCard.bank_name).asc(), func.lower(BankCard.card_name).asc()
        )
    else:
        stmt = stmt.order_by(BankCard.created_at.desc())

    cards = db.execute(stmt).scalars().all()
    if not cards:
        return []

    counts_rows = db.execute(
        select(CardOfferLink.card_id, func.count(CardOfferLink.id))
        .where(CardOfferLink.card_id.in_([c.id for c in cards]))
        .group_by(CardOfferLink.card_id)
    ).all()
    counts = {cid: int(cnt) for cid, cnt in counts_rows}
    benefit_counts = _catalogue_benefit_counts(
        db, [c.catalogue_card_id for c in cards if c.catalogue_card_id is not None]
    )
    return [
        _card_to_out(
            c,
            counts.get(c.id, 0),
            benefit_counts.get(c.catalogue_card_id, 0)
            if c.catalogue_card_id
            else 0,
        )
        for c in cards
    ]


def get_card_detail(
    db: Session, user_id: uuid.UUID, card_id: uuid.UUID
) -> CardDetailOut:
    card = _get_card_or_404(db, user_id, card_id)
    offers = [
        _offer_to_out(link.offer)
        for link in sorted(
            card.offer_links,
            key=lambda l: (l.offer.status != "active", l.offer.title.lower()),
        )
        if link.offer is not None
    ]
    benefit_count = (
        _catalogue_benefit_counts(db, [card.catalogue_card_id]).get(
            card.catalogue_card_id, 0
        )
        if card.catalogue_card_id
        else 0
    )
    base = _card_to_out(card, len(offers), benefit_count)
    return CardDetailOut(**base.model_dump(), offers=offers)


def create_card(db: Session, user_id: uuid.UUID, payload: CardCreate) -> CardOut:
    card = BankCard(user_id=user_id, **payload.model_dump())
    db.add(card)
    db.commit()
    db.refresh(card)
    benefit_count = (
        _catalogue_benefit_counts(db, [card.catalogue_card_id]).get(
            card.catalogue_card_id, 0
        )
        if card.catalogue_card_id
        else 0
    )
    return _card_to_out(card, 0, benefit_count)


def update_card(
    db: Session, user_id: uuid.UUID, card_id: uuid.UUID, payload: CardUpdate
) -> CardOut:
    card = _get_card_or_404(db, user_id, card_id)
    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(card, field, value)
    db.commit()
    db.refresh(card)
    offer_count = db.execute(
        select(func.count(CardOfferLink.id)).where(CardOfferLink.card_id == card.id)
    ).scalar_one()
    benefit_count = (
        _catalogue_benefit_counts(db, [card.catalogue_card_id]).get(
            card.catalogue_card_id, 0
        )
        if card.catalogue_card_id
        else 0
    )
    return _card_to_out(card, int(offer_count), benefit_count)


def delete_card(db: Session, user_id: uuid.UUID, card_id: uuid.UUID) -> None:
    card = _get_card_or_404(db, user_id, card_id)
    db.delete(card)
    db.commit()


def list_offers(
    db: Session,
    user_id: uuid.UUID,
    *,
    search: str | None = None,
    category: str | None = None,
    status: str | None = None,
    card_id: uuid.UUID | None = None,
) -> list[CardOfferOut]:
    stmt = (
        select(CardOffer)
        .where(CardOffer.user_id == user_id)
        .options(selectinload(CardOffer.card_links).selectinload(CardOfferLink.card))
    )
    if search and search.strip():
        term = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                CardOffer.title.ilike(term),
                CardOffer.category.ilike(term),
                CardOffer.eligible_platforms.ilike(term),
                CardOffer.description.ilike(term),
            )
        )
    if category:
        stmt = stmt.where(func.lower(CardOffer.category) == category.strip().lower())
    if status:
        stmt = stmt.where(CardOffer.status == status)
    if card_id:
        stmt = stmt.join(CardOfferLink, CardOfferLink.offer_id == CardOffer.id).where(
            CardOfferLink.card_id == card_id
        )

    stmt = stmt.order_by(CardOffer.created_at.desc())
    offers = db.execute(stmt).scalars().unique().all()
    return [_offer_to_out(o) for o in offers]


def create_offer(
    db: Session, user_id: uuid.UUID, payload: CardOfferCreate
) -> CardOfferOut:
    card_ids = _validate_user_card_ids(db, user_id, payload.card_ids)
    data = payload.model_dump(exclude={"card_ids"})
    offer = CardOffer(user_id=user_id, **data)
    db.add(offer)
    db.flush()
    for cid in card_ids:
        db.add(CardOfferLink(card_id=cid, offer_id=offer.id))
    db.commit()
    return _offer_to_out(_get_offer_or_404(db, user_id, offer.id))


def update_offer(
    db: Session,
    user_id: uuid.UUID,
    offer_id: uuid.UUID,
    payload: CardOfferUpdate,
) -> CardOfferOut:
    offer = _get_offer_or_404(db, user_id, offer_id)
    updates = payload.model_dump(exclude_unset=True, exclude={"card_ids"})
    for field, value in updates.items():
        setattr(offer, field, value)

    if payload.card_ids is not None:
        new_card_ids = set(_validate_user_card_ids(db, user_id, payload.card_ids))
        existing_links = {link.card_id: link for link in offer.card_links}
        for cid, link in existing_links.items():
            if cid not in new_card_ids:
                db.delete(link)
        for cid in new_card_ids:
            if cid not in existing_links:
                db.add(CardOfferLink(card_id=cid, offer_id=offer.id))

    db.commit()
    return _offer_to_out(_get_offer_or_404(db, user_id, offer.id))


def delete_offer(db: Session, user_id: uuid.UUID, offer_id: uuid.UUID) -> None:
    offer = _get_offer_or_404(db, user_id, offer_id)
    db.delete(offer)
    db.commit()


def list_owner_directory(
    db: Session,
    user_id: uuid.UUID,
    *,
    ownership_type: str | None = None,
    search: str | None = None,
) -> list[OwnerDirectoryEntry]:
    stmt = (
        select(BankCard)
        .where(BankCard.user_id == user_id)
        .options(
            selectinload(BankCard.offer_links)
            .selectinload(CardOfferLink.offer)
            .selectinload(CardOffer.card_links)
            .selectinload(CardOfferLink.card)
        )
        .order_by(
            BankCard.ownership_type.asc(),
            func.lower(BankCard.owner_name).asc(),
            func.lower(BankCard.bank_name).asc(),
        )
    )
    if ownership_type:
        stmt = stmt.where(BankCard.ownership_type == ownership_type)
    if search and search.strip():
        term = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                BankCard.owner_name.ilike(term),
                BankCard.bank_name.ilike(term),
                BankCard.card_name.ilike(term),
            )
        )
    cards = db.execute(stmt).scalars().all()
    benefit_counts = _catalogue_benefit_counts(
        db, [c.catalogue_card_id for c in cards if c.catalogue_card_id is not None]
    )
    grouped: dict[tuple[str, str], list[CardDetailOut]] = {}
    for c in cards:
        offers = [_offer_to_out(link.offer) for link in c.offer_links if link.offer]
        bcount = (
            benefit_counts.get(c.catalogue_card_id, 0)
            if c.catalogue_card_id
            else 0
        )
        detail = CardDetailOut(
            **_card_to_out(c, len(offers), bcount).model_dump(), offers=offers
        )
        key = (c.owner_name.strip().lower(), c.ownership_type)
        grouped.setdefault(key, []).append(detail)

    entries: list[OwnerDirectoryEntry] = []
    for (_, own_type), group_cards in grouped.items():
        offer_ids = {o.id for gc in group_cards for o in gc.offers}
        total_b = sum(gc.benefit_count for gc in group_cards)
        entries.append(
            OwnerDirectoryEntry(
                owner_name=group_cards[0].owner_name,
                ownership_type=own_type,  # type: ignore[arg-type]
                card_count=len(group_cards),
                offer_count=len(offer_ids) + total_b,
                cards=group_cards,
            )
        )
    return entries


def find_best_cards(
    db: Session, user_id: uuid.UUID, payload: CardFinderRequest
) -> CardFinderResponse:
    today = date.today()
    stmt = (
        select(CardOffer)
        .where(CardOffer.user_id == user_id)
        .options(selectinload(CardOffer.card_links).selectinload(CardOfferLink.card))
    )
    if payload.category and payload.category.strip():
        stmt = stmt.where(
            func.lower(CardOffer.category) == payload.category.strip().lower()
        )
    offers = db.execute(stmt).scalars().all()
    merchant_query = payload.merchant.strip().lower() if payload.merchant else None

    results: list[CardFinderResult] = []
    for offer in offers:
        if merchant_query:
            haystack = " ".join(
                filter(
                    None,
                    [
                        offer.title,
                        offer.eligible_platforms,
                        offer.description,
                        offer.category,
                    ],
                )
            ).lower()
            if merchant_query not in haystack:
                continue

        is_expired = offer.status == "expired" or (
            offer.valid_until is not None and offer.valid_until < today
        )
        is_future = offer.valid_from is not None and offer.valid_from > today

        for link in offer.card_links:
            card = link.card
            if card is None:
                continue
            if card.status != "active":
                results.append(
                    CardFinderResult(
                        card=CardLinkedSummary.model_validate(card),
                        offer=CardOfferSummary.model_validate(offer),
                        eligibility="expired",
                        expected_benefit=None,
                        reason="Card is marked inactive.",
                        description=offer.description,
                        terms=offer.terms,
                    )
                )
                continue

            if is_expired or is_future:
                results.append(
                    CardFinderResult(
                        card=CardLinkedSummary.model_validate(card),
                        offer=CardOfferSummary.model_validate(offer),
                        eligibility="expired",
                        expected_benefit=None,
                        reason=(
                            "Offer is expired or past its validity date."
                            if is_expired
                            else f"Offer starts on {offer.valid_from}."
                        ),
                        description=offer.description,
                        terms=offer.terms,
                    )
                )
                continue

            if (
                offer.min_transaction_amount is not None
                and payload.amount < offer.min_transaction_amount
            ):
                results.append(
                    CardFinderResult(
                        card=CardLinkedSummary.model_validate(card),
                        offer=CardOfferSummary.model_validate(offer),
                        eligibility="below_minimum",
                        expected_benefit=None,
                        reason=f"Requires minimum spend of ₹{offer.min_transaction_amount:,.2f}.",
                        description=offer.description,
                        terms=offer.terms,
                    )
                )
                continue

            candidates: list[Decimal] = []
            if offer.discount_percent is not None and offer.discount_percent > 0:
                candidates.append(payload.amount * offer.discount_percent / Decimal("100"))
            if offer.cashback_percent is not None and offer.cashback_percent > 0:
                candidates.append(payload.amount * offer.cashback_percent / Decimal("100"))
            if offer.flat_discount_amount is not None and offer.flat_discount_amount > 0:
                candidates.append(offer.flat_discount_amount)

            if not candidates:
                results.append(
                    CardFinderResult(
                        card=CardLinkedSummary.model_validate(card),
                        offer=CardOfferSummary.model_validate(offer),
                        eligibility="verify_eligibility",
                        expected_benefit=None,
                        reason="Benefit amount not quantified; check offer terms and eligibility.",
                        description=offer.description,
                        terms=offer.terms,
                    )
                )
                continue

            benefit = max(candidates)
            capped = False
            if offer.max_benefit_amount is not None and benefit > offer.max_benefit_amount:
                benefit = offer.max_benefit_amount
                capped = True
            benefit = _q2(benefit)
            reason = (
                f"Calculated from entered offer rule (capped at ₹{offer.max_benefit_amount:,.2f})."
                if capped
                else "Calculated from entered offer rule."
            )
            results.append(
                CardFinderResult(
                    card=CardLinkedSummary.model_validate(card),
                    offer=CardOfferSummary.model_validate(offer),
                    eligibility="calculated",
                    expected_benefit=benefit,
                    reason=reason,
                    description=offer.description,
                    terms=offer.terms,
                    source="manual_offer",
                )
            )

    # Also evaluate permanent reward rules from linked CardCatalogue cards!
    cat_q = (payload.category or "").strip().lower()
    user_cards = (
        db.execute(
            select(BankCard).where(
                BankCard.user_id == user_id,
                BankCard.catalogue_card_id.is_not(None),
            )
        )
        .scalars()
        .all()
    )
    if user_cards:
        cat_ids = list({c.catalogue_card_id for c in user_cards if c.catalogue_card_id})
        cats = {
            row.id: row
            for row in db.execute(
                select(CardCatalogue).where(CardCatalogue.id.in_(cat_ids))
            )
            .scalars()
            .all()
        }
        cat_aliases: dict[str, set[str]] = {
            "food delivery": {"food_delivery", "food", "dining"},
            "dining": {"dining", "food_delivery", "food"},
            "online shopping": {"online_shopping", "online", "ecommerce", "shopping"},
            "travel": {"travel", "flights", "hotels"},
            "flights": {"flights", "travel"},
            "hotels": {"hotels", "travel"},
            "fuel": {"fuel"},
            "movies": {"movies", "entertainment"},
            "entertainment": {"entertainment", "movies", "ott"},
            "grocery": {"grocery", "groceries"},
            "recharge & bills": {"utility", "utilities", "bills", "recharge"},
            "electronics": {"electronics", "online_shopping"},
            "cashback": {"default", "online_shopping", "cashback"},
            "reward points": {"default", "reward_points"},
        }
        target_cats = cat_aliases.get(cat_q, {cat_q.replace(" ", "_")} if cat_q else set())

        for card in user_cards:
            if card.status != "active" or card.catalogue_card_id not in cats:
                continue
            cat_row = cats[card.catalogue_card_id]
            rewards = cat_row.rewards_json if isinstance(cat_row.rewards_json, list) else []
            for r_idx, reward in enumerate(rewards):
                raw_cat = str(reward.get("category") or "DEFAULT").strip().lower()
                merchants_raw = reward.get("merchants")
                merchant_str = (
                    ", ".join(str(m) for m in merchants_raw if m)
                    if isinstance(merchants_raw, list)
                    else (str(merchants_raw).strip() if merchants_raw else "")
                )
                r_type = str(reward.get("rewardType") or "BENEFIT").replace("_", " ").title()

                cat_match = (
                    not cat_q
                    or raw_cat in target_cats
                    or cat_q in raw_cat.replace("_", " ")
                    or raw_cat == "default"
                )
                if not cat_match:
                    continue
                if merchant_query:
                    m_hay = f"{merchant_str} {raw_cat} {cat_row.card_name}".lower()
                    if merchant_query not in m_hay and raw_cat != "default":
                        continue
                    if merchant_query not in m_hay and raw_cat == "default":
                        # Only include DEFAULT base rate when no merchant-specific match was excluded.
                        pass

                rate_raw = reward.get("ratePct")
                cap_raw = reward.get("monthlyCapRs")
                rate_dec = Decimal(str(rate_raw)) if isinstance(rate_raw, (int, float)) else None
                cap_dec = Decimal(str(cap_raw)) if isinstance(cap_raw, (int, float)) else None

                title_target = merchant_str or raw_cat.replace("_", " ").title()
                title = (
                    f"{rate_dec:g}% {r_type} on {title_target}"
                    if rate_dec is not None
                    else f"{r_type} on {title_target}"
                )
                synth_offer = CardOfferSummary(
                    id=uuid.uuid5(cat_row.id, f"reward-{r_idx}"),
                    title=title,
                    category=raw_cat.replace("_", " ").title(),
                    status="active",
                    cashback_percent=rate_dec if "cashback" in r_type.lower() else None,
                    discount_percent=rate_dec if "cashback" not in r_type.lower() else None,
                    max_benefit_amount=cap_dec,
                    usage_cap=f"₹{cap_dec:,.0f}/month" if cap_dec is not None else None,
                    eligible_platforms=merchant_str or None,
                )

                if rate_dec is None or rate_dec <= 0:
                    results.append(
                        CardFinderResult(
                            card=CardLinkedSummary.model_validate(card),
                            offer=synth_offer,
                            eligibility="verify_eligibility",
                            expected_benefit=None,
                            reason="Standard card benefit (rate varies; check issuer terms).",
                            source="catalogue_benefit",
                        )
                    )
                    continue

                benefit = payload.amount * rate_dec / Decimal("100")
                capped = False
                if cap_dec is not None and benefit > cap_dec:
                    benefit = cap_dec
                    capped = True
                benefit = _q2(benefit)
                reason = (
                    f"Standard card reward rate (capped at ₹{cap_dec:,.2f}/month)."
                    if capped
                    else "Standard card reward rate from CardAdvisor (CC BY 4.0)."
                )
                if raw_cat == "default" and merchant_query and merchant_query not in merchant_str.lower():
                    reason = f"Base card earn rate ({rate_dec:g}%) — verify merchant MCC."
                results.append(
                    CardFinderResult(
                        card=CardLinkedSummary.model_validate(card),
                        offer=synth_offer,
                        eligibility="calculated",
                        expected_benefit=benefit,
                        reason=reason,
                        source="catalogue_benefit",
                    )
                )

    rank = {
        "calculated": 0,
        "verify_eligibility": 1,
        "below_minimum": 2,
        "expired": 3,
    }
    results.sort(
        key=lambda r: (
            rank[r.eligibility],
            -(r.expected_benefit or Decimal("0")),
            r.card.bank_name.lower(),
        )
    )
    return CardFinderResponse(
        amount=payload.amount,
        category=payload.category,
        merchant=payload.merchant,
        results=results,
    )


def load_sample_data(db: Session, user_id: uuid.UUID) -> SampleLoadResponse:
    existing = db.execute(
        select(func.count(BankCard.id)).where(BankCard.user_id == user_id)
    ).scalar_one()
    if existing > 0:
        return SampleLoadResponse(
            cards_created=0,
            offers_created=0,
            message="Sample data skipped because you already have cards saved.",
        )

    sample_cards = [
        BankCard(
            user_id=user_id,
            bank_name="HDFC Bank",
            card_name="Millennia",
            card_type="credit",
            card_network="mastercard",
            card_image_path="/images/cards/hdfc/millennia.svg",
            last_four="4821",
            color_theme="navy",
            status="active",
            owner_name="Me",
            ownership_type="mine",
            joining_fee=Decimal("1000.00"),
            annual_fee=Decimal("1000.00"),
            renewal_fee=Decimal("1000.00"),
            category="Cashback",
            notes="Sample card — replace with your actual card details.",
        ),
        BankCard(
            user_id=user_id,
            bank_name="SBI Card",
            card_name="Cashback SBI Card",
            card_type="credit",
            card_network="visa",
            card_image_path="/images/cards/sbi/default.svg",
            last_four="9104",
            color_theme="blue",
            status="active",
            owner_name="Me",
            ownership_type="mine",
            joining_fee=Decimal("999.00"),
            annual_fee=Decimal("999.00"),
            renewal_fee=Decimal("999.00"),
            category="Online Shopping",
            notes="Sample card — verify current terms before relying on offers.",
        ),
        BankCard(
            user_id=user_id,
            bank_name="ICICI Bank",
            card_name="Coral",
            card_type="credit",
            card_network="rupay",
            card_image_path="/images/cards/icici/default.svg",
            last_four="3319",
            color_theme="crimson",
            status="active",
            owner_name="Arjun",
            ownership_type="friend",
            joining_fee=Decimal("500.00"),
            annual_fee=Decimal("500.00"),
            category="Movies & Lounge",
        ),
        BankCard(
            user_id=user_id,
            bank_name="Axis Bank",
            card_name="Airtel Axis",
            card_type="credit",
            card_network="mastercard",
            card_image_path="/images/cards/axis/default.svg",
            last_four="7742",
            color_theme="violet",
            status="active",
            owner_name="Priya",
            ownership_type="friend",
            joining_fee=Decimal("500.00"),
            annual_fee=Decimal("500.00"),
            category="Utility & Food",
        ),
        BankCard(
            user_id=user_id,
            bank_name="Kotak Mahindra Bank",
            card_name="811 Dream Different",
            card_type="debit",
            card_network="visa",
            card_image_path="/images/cards/kotak/default.svg",
            last_four="6520",
            color_theme="emerald",
            status="active",
            owner_name="Rahul",
            ownership_type="friend",
            joining_fee=Decimal("0.00"),
            annual_fee=Decimal("0.00"),
            category="Debit",
        ),
    ]
    db.add_all(sample_cards)
    db.flush()

    hdfc, sbi, icici, axis, _kotak = sample_cards
    sample_offers = [
        (
            CardOffer(
                user_id=user_id,
                title="5% Cashback on Online Spends",
                category="Online Shopping",
                description="Sample offer: 5% cashback on eligible online merchants.",
                cashback_percent=Decimal("5.00"),
                max_benefit_amount=Decimal("1000.00"),
                min_transaction_amount=Decimal("100.00"),
                usage_cap="₹1,000/month",
                eligible_platforms="Amazon, Flipkart, Myntra",
                status="active",
                terms="Sample manually entered offer — verify with issuer.",
            ),
            [hdfc, sbi],
        ),
        (
            CardOffer(
                user_id=user_id,
                title="10% Cashback on Food Delivery",
                category="Food Delivery",
                description="Sample offer: 10% cashback on Swiggy and Zomato orders.",
                cashback_percent=Decimal("10.00"),
                max_benefit_amount=Decimal("500.00"),
                min_transaction_amount=Decimal("250.00"),
                usage_cap="₹500/month",
                eligible_platforms="Swiggy, Zomato, BigBasket",
                status="active",
                terms="Sample manually entered offer — verify eligibility.",
            ),
            [axis],
        ),
        (
            CardOffer(
                user_id=user_id,
                title="25% Off Weekend Dining",
                category="Dining",
                description="Sample offer: Instant discount at partner restaurants.",
                discount_percent=Decimal("25.00"),
                max_benefit_amount=Decimal("600.00"),
                min_transaction_amount=Decimal("1000.00"),
                usage_cap="2x per month",
                eligible_platforms="Dineout, EazyDiner",
                status="active",
                terms="Sample manually entered offer — verify restaurant participation.",
            ),
            [hdfc, icici],
        ),
        (
            CardOffer(
                user_id=user_id,
                title="25% Off Movie Tickets (BookMyShow)",
                category="Movies",
                description="Sample offer: Up to ₹100 off on movie tickets.",
                discount_percent=Decimal("25.00"),
                max_benefit_amount=Decimal("100.00"),
                min_transaction_amount=Decimal("200.00"),
                usage_cap="2x per month",
                eligible_platforms="BookMyShow",
                status="active",
            ),
            [icici],
        ),
    ]
    for offer, cards in sample_offers:
        db.add(offer)
        db.flush()
        for c in cards:
            db.add(CardOfferLink(card_id=c.id, offer_id=offer.id))

    db.commit()
    return SampleLoadResponse(
        cards_created=len(sample_cards),
        offers_created=len(sample_offers),
        message=f"Loaded {len(sample_cards)} sample cards and {len(sample_offers)} sample offers.",
    )
