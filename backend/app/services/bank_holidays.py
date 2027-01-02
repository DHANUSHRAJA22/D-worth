"""India-specific banking working days, Saturday rules, and state holidays.

Rules implemented:
- Sundays: Non-working day.
- Saturdays (RBI Negotiable Instruments Act guideline):
  * 1st, 3rd, 5th Saturday -> Bank working day (unless an RBI/State holiday).
  * 2nd, 4th Saturday -> Bank holiday.
- National & state-specific RBI holidays (cached in ``bank_holidays`` table
  and seeded deterministically for major Indian states/UTs).
- Trading holidays (NSE/BSE equity market closures) are tracked separately and
  never conflated with banking holidays.
"""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.calendar import BankHoliday
from app.schemas.calendar import BankDayStatusOut

SUPPORTED_INDIAN_STATES: list[str] = [
    "All India",
    "Tamil Nadu",
    "Maharashtra",
    "Karnataka",
    "Delhi",
    "Gujarat",
    "Kerala",
    "Telangana",
    "West Bengal",
]

# Fixed national / RBI bank holidays (month, day, name, holiday_type, states)
# Note: lunar/festival dates for 2026 & 2027 are included explicitly below.
FIXED_NATIONAL_HOLIDAYS: list[tuple[int, int, str, str, str]] = [
    (1, 26, "Republic Day", "public_holiday", "ALL"),
    (4, 14, "Dr. B.R. Ambedkar Jayanti", "bank_holiday", "ALL"),
    (5, 1, "May Day / Labour Day", "bank_holiday", "Tamil Nadu"),
    (5, 1, "Maharashtra Day", "public_holiday", "Maharashtra"),
    (8, 15, "Independence Day", "public_holiday", "ALL"),
    (10, 2, "Mahatma Gandhi Jayanti", "public_holiday", "ALL"),
    (12, 25, "Christmas Day", "public_holiday", "ALL"),
]

# Annual RBI / State / NSE trading holidays for 2026–2027
DATED_HOLIDAYS: list[tuple[date, str, str, str]] = [
    # --- 2026 ---
    (date(2026, 1, 15), "Pongal / Makar Sankranti", "bank_holiday", "Tamil Nadu"),
    (date(2026, 1, 16), "Thiruvalluvar Day", "bank_holiday", "Tamil Nadu"),
    (date(2026, 1, 17), "Uzhavar Thirunal", "bank_holiday", "Tamil Nadu"),
    (date(2026, 3, 20), "Gudi Padwa / Ugadi", "bank_holiday", "Maharashtra"),
    (date(2026, 3, 20), "Ugadi", "bank_holiday", "Karnataka"),
    (date(2026, 4, 1), "Annual Bank Closing", "bank_holiday", "ALL"),
    (date(2026, 4, 3), "Good Friday", "public_holiday", "ALL"),
    (date(2026, 4, 3), "Good Friday (Market Closed)", "trading_holiday", "ALL"),
    (date(2026, 4, 14), "Tamil New Year (Puthandu)", "bank_holiday", "Tamil Nadu"),
    (date(2026, 4, 14), "Dr. Ambedkar Jayanti (Market Closed)", "trading_holiday", "ALL"),
    (date(2026, 5, 1), "Maharashtra Day (Market Closed)", "trading_holiday", "ALL"),
    (date(2026, 8, 26), "Onam (Thiru Onam)", "bank_holiday", "Kerala"),
    (date(2026, 9, 14), "Vinayagar Chaturthi / Ganesh Chaturthi", "bank_holiday", "Tamil Nadu"),
    (date(2026, 9, 14), "Ganesh Chaturthi", "bank_holiday", "Maharashtra"),
    (date(2026, 10, 2), "Gandhi Jayanti (Market Closed)", "trading_holiday", "ALL"),
    (date(2026, 10, 19), "Ayudha Pooja / Maha Navami", "bank_holiday", "Tamil Nadu"),
    (date(2026, 10, 20), "Vijayadashami / Dussehra", "public_holiday", "ALL"),
    (date(2026, 10, 20), "Dussehra (Market Closed)", "trading_holiday", "ALL"),
    (date(2026, 11, 1), "Kannada Rajyotsava", "bank_holiday", "Karnataka"),
    (date(2026, 11, 8), "Deepavali / Diwali", "public_holiday", "ALL"),
    (date(2026, 12, 25), "Christmas (Market Closed)", "trading_holiday", "ALL"),
    # --- 2027 ---
    (date(2027, 1, 1), "New Year's Day (Bank Closure)", "bank_holiday", "Tamil Nadu"),
    (date(2027, 1, 14), "Bhogi", "bank_holiday", "Tamil Nadu"),
    (date(2027, 1, 15), "Pongal / Makar Sankranti", "bank_holiday", "Tamil Nadu"),
    (date(2027, 1, 16), "Thiruvalluvar Day", "bank_holiday", "Tamil Nadu"),
    (date(2027, 1, 17), "Uzhavar Thirunal", "bank_holiday", "Tamil Nadu"),
    (date(2027, 1, 26), "Republic Day (Market Closed)", "trading_holiday", "ALL"),
    (date(2027, 3, 22), "Holi (Market Closed)", "trading_holiday", "ALL"),
    (date(2027, 3, 22), "Holi", "bank_holiday", "Maharashtra"),
    (date(2027, 3, 22), "Holi", "bank_holiday", "Delhi"),
    (date(2027, 3, 26), "Good Friday", "public_holiday", "ALL"),
    (date(2027, 3, 26), "Good Friday (Market Closed)", "trading_holiday", "ALL"),
    (date(2027, 4, 1), "Annual Closing of Bank Accounts", "bank_holiday", "ALL"),
    (date(2027, 4, 8), "Gudi Padwa / Ugadi", "bank_holiday", "Maharashtra"),
    (date(2027, 4, 8), "Ugadi", "bank_holiday", "Karnataka"),
    (date(2027, 4, 14), "Tamil New Year (Puthandu)", "bank_holiday", "Tamil Nadu"),
    (date(2027, 4, 14), "Dr. Ambedkar Jayanti (Market Closed)", "trading_holiday", "ALL"),
    (date(2027, 5, 1), "Maharashtra Day (Market Closed)", "trading_holiday", "ALL"),
    (date(2027, 8, 15), "Independence Day (Market Closed)", "trading_holiday", "ALL"),
    (date(2027, 9, 4), "Vinayagar Chaturthi", "bank_holiday", "Tamil Nadu"),
    (date(2027, 9, 4), "Ganesh Chaturthi", "bank_holiday", "Maharashtra"),
    (date(2027, 10, 2), "Gandhi Jayanti (Market Closed)", "trading_holiday", "ALL"),
    (date(2027, 10, 9), "Ayudha Pooja", "bank_holiday", "Tamil Nadu"),
    (date(2027, 10, 10), "Vijayadashami / Dussehra", "public_holiday", "ALL"),
    (date(2027, 10, 28), "Deepavali / Diwali", "public_holiday", "ALL"),
    (date(2027, 10, 29), "Diwali Balipratipada (Market Closed)", "trading_holiday", "ALL"),
    (date(2027, 11, 1), "Kannada Rajyotsava", "bank_holiday", "Karnataka"),
    (date(2027, 12, 25), "Christmas (Market Closed)", "trading_holiday", "ALL"),
]


def ensure_holidays_seeded(db: Session, start_year: int = 2026, end_year: int = 2027) -> None:
    """Seed national, state, and trading holidays idempotently into ``bank_holidays``."""
    existing = set(
        db.execute(
            select(BankHoliday.holiday_date, BankHoliday.state, BankHoliday.name)
        ).all()
    )
    to_add: list[BankHoliday] = []

    for year in range(start_year, end_year + 1):
        for month, day, name, htype, state in FIXED_NATIONAL_HOLIDAYS:
            d = date(year, month, day)
            key = (d, state, name)
            if key not in existing:
                existing.add(key)
                to_add.append(
                    BankHoliday(
                        holiday_date=d,
                        name=name,
                        state=state,
                        holiday_type=htype,
                        source_url="https://www.rbi.org.in/Scripts/HolidayMatrixDisplay.aspx",
                    )
                )

    for d, name, htype, state in DATED_HOLIDAYS:
        key = (d, state, name)
        if key not in existing:
            existing.add(key)
            to_add.append(
                BankHoliday(
                    holiday_date=d,
                    name=name,
                    state=state,
                    holiday_type=htype,
                    source_url="https://www.rbi.org.in/Scripts/HolidayMatrixDisplay.aspx",
                )
            )

    if to_add:
        db.add_all(to_add)
        db.commit()


def saturday_occurrence_in_month(d: date) -> int:
    """Return 1..5 for which Saturday of the month ``d`` is (caller ensures weekday()==5)."""
    return (d.day - 1) // 7 + 1


def evaluate_bank_days(
    db: Session,
    start_date: date,
    end_date: date,
    banking_state: str,
) -> list[BankDayStatusOut]:
    """Evaluate banking working status & trading status across ``[start_date, end_date]``."""
    ensure_holidays_seeded(db, min(2026, start_date.year), max(2027, end_date.year))

    state_filters = ["ALL"]
    if banking_state and banking_state != "All India":
        state_filters.append(banking_state)

    rows = (
        db.execute(
            select(BankHoliday).where(
                BankHoliday.holiday_date >= start_date,
                BankHoliday.holiday_date <= end_date,
                BankHoliday.state.in_(state_filters),
            )
        )
        .scalars()
        .all()
    )

    by_date: dict[date, list[BankHoliday]] = {}
    for row in rows:
        by_date.setdefault(row.holiday_date, []).append(row)

    results: list[BankDayStatusOut] = []
    cur = start_date
    while cur <= end_date:
        day_rows = by_date.get(cur, [])
        bank_or_public = [
            r for r in day_rows if r.holiday_type in ("bank_holiday", "public_holiday")
        ]
        trading_closed = [
            r for r in day_rows if r.holiday_type == "trading_holiday"
        ]

        holiday_names = list(dict.fromkeys(r.name for r in bank_or_public))
        trading_names = list(dict.fromkeys(r.name for r in trading_closed))

        weekday = cur.weekday()  # Mon=0 .. Sat=5, Sun=6
        if weekday == 6:
            kind = "sunday"
            is_bank_working = False
            label = "Sunday (Bank closed)"
            is_trading_day = False
        elif weekday == 5:
            sat_idx = saturday_occurrence_in_month(cur)
            is_trading_day = False
            if sat_idx == 2:
                kind = "second_saturday"
                is_bank_working = False
                label = "2nd Saturday (Bank holiday)"
            elif sat_idx == 4:
                kind = "fourth_saturday"
                is_bank_working = False
                label = "4th Saturday (Bank holiday)"
            elif bank_or_public:
                kind = (
                    "public_holiday"
                    if any(r.holiday_type == "public_holiday" for r in bank_or_public)
                    else "bank_holiday"
                )
                is_bank_working = False
                label = holiday_names[0]
            else:
                kind = "working"
                is_bank_working = True
                ordinal = {1: "1st", 3: "3rd", 5: "5th"}.get(sat_idx, f"{sat_idx}th")
                label = f"{ordinal} Saturday (Banks open)"
        elif bank_or_public:
            kind = (
                "public_holiday"
                if any(r.holiday_type == "public_holiday" for r in bank_or_public)
                else "bank_holiday"
            )
            is_bank_working = False
            label = holiday_names[0]
            is_trading_day = len(trading_closed) == 0
        else:
            kind = "working"
            is_bank_working = True
            label = "Bank working day"
            is_trading_day = len(trading_closed) == 0

        results.append(
            BankDayStatusOut(
                date=cur,
                is_bank_working=is_bank_working,
                is_trading_day=is_trading_day,
                kind=kind,  # type: ignore[arg-type]
                label=label,
                holiday_names=holiday_names,
                trading_holiday_names=trading_names,
            )
        )
        cur += timedelta(days=1)

    return results
