from __future__ import annotations

import io
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import qrcode
from qrcode.image.svg import SvgPathImage
from sqlalchemy.orm import Session

from app.models import BillingSettings, Invoice, User

OPEN_STATUSES = {"outstanding", "payment_sent", "disputed", "overdue", "needs_salary"}
VENMO_HANDLE = re.compile(r"^[A-Za-z0-9_-]{1,30}$")
ZELLE_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
ZELLE_PHONE = re.compile(r"^\+?[0-9][0-9 .()-]{6,20}$")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _aware(when: datetime | None) -> datetime | None:
    if when is None:
        return None
    if when.tzinfo is None:
        return when.replace(tzinfo=timezone.utc)
    return when


def get_settings_row(db: Session) -> BillingSettings:
    row = db.get(BillingSettings, 1)
    if row is None:
        row = BillingSettings(id=1, enabled=False, grace_days=30, terms_version=1, updated_at=utcnow())
        db.add(row)
        db.flush()
    return row


def normalize_venmo(handle: str) -> str:
    value = (handle or "").strip().lstrip("@")
    if not value:
        return ""
    if not VENMO_HANDLE.fullmatch(value):
        raise ValueError("Venmo handle is invalid")
    return value


def normalize_zelle(destination: str) -> str:
    value = (destination or "").strip()
    if not value:
        return ""
    if ZELLE_EMAIL.fullmatch(value) or ZELLE_PHONE.fullmatch(value):
        return value
    raise ValueError("Zelle destination must be an email or phone number")


def terms_payload(row: BillingSettings) -> dict:
    fee = ""
    if row.enabled and row.fee_type == "flat" and row.fee_flat_cents:
        fee = f"${row.fee_flat_cents / 100:.2f} flat success fee"
    elif row.enabled and row.fee_type == "percent" and row.fee_percent:
        fee = f"{row.fee_percent}% of first-month salary"
    installments = f" You may pay in {row.installment_count} installments." if row.installment_count else ""
    summary = (
        "No fee is due until you mark an application Offer accepted / Hired. "
        + (f"The success fee is {fee}.{installments} " if fee else "Billing is off until an administrator sets the fee. ")
        + f"Payment is due within {row.grace_days} days by Venmo or Zelle. "
        "SierraX-RaptorScout never collects card or bank details."
    )
    return {
        "enabled": bool(row.enabled),
        "fee_type": row.fee_type,
        "fee_flat_cents": row.fee_flat_cents,
        "fee_percent": row.fee_percent,
        "grace_days": row.grace_days,
        "installment_count": row.installment_count,
        "venmo_handle": row.venmo_handle,
        "zelle_destination": row.zelle_destination,
        "terms_version": row.terms_version,
        "summary": summary,
        "future_note": "Venmo Business through PayPal Checkout could be added later.",
    }


def user_accepted(user: User, row: BillingSettings) -> bool:
    return bool(row.enabled) and user.billing_terms_version == row.terms_version and user.billing_terms_accepted_at is not None


def amount_due(invoice: Invoice) -> int:
    return max(0, invoice.amount_cents - invoice.discount_cents)


def refresh_status(invoice: Invoice) -> Invoice:
    due = _aware(invoice.due_at)
    if invoice.status in {"outstanding", "payment_sent", "disputed"} and due and due < utcnow():
        invoice.status = "overdue"
    return invoice


def billing_blocks_apply(db: Session, user: User) -> bool:
    rows = db.query(Invoice).filter(Invoice.user_id == user.id, Invoice.status.in_(tuple(OPEN_STATUSES))).all()
    for invoice in rows:
        refresh_status(invoice)
        if invoice.status == "overdue":
            return True
    return False


def billing_warning(db: Session, user: User) -> str:
    rows = db.query(Invoice).filter(Invoice.user_id == user.id, Invoice.status.in_(tuple(OPEN_STATUSES))).all()
    overdue = False
    open_invoice = False
    for invoice in rows:
        refresh_status(invoice)
        if invoice.status == "overdue":
            overdue = True
        elif invoice.status in OPEN_STATUSES:
            open_invoice = True
    if overdue:
        return "An invoice is overdue. Auto-apply is paused until staff confirm payment."
    if any(invoice.status == "needs_salary" for invoice in rows):
        return "An invoice needs your first-month salary before the success fee can be calculated."
    if open_invoice:
        return "A success-fee invoice is open. Auto-apply pauses if it is still unpaid after the grace period."
    return ""


def fee_amount(row: BillingSettings, salary_cents: int | None) -> int:
    if row.fee_type == "flat":
        if not row.fee_flat_cents:
            raise ValueError("Flat fee is not set")
        return row.fee_flat_cents
    if row.fee_type == "percent":
        if not row.fee_percent:
            raise ValueError("Percent fee is not set")
        if not salary_cents:
            raise ValueError("First-month salary is required for a percent fee")
        return max(1, (salary_cents * row.fee_percent) // 100)
    raise ValueError("Billing fee is not set")


def venmo_link(handle: str, amount_cents: int, invoice_id: str) -> str:
    if not handle:
        return ""
    amount = f"{amount_cents / 100:.2f}"
    note = quote(f"SierraX-RaptorScout invoice {invoice_id}")
    return f"https://venmo.com/{handle}?txn=pay&amount={amount}&note={note}"


def qr_svg(payload: str) -> str:
    if not payload:
        return ""
    img = qrcode.make(payload, image_factory=SvgPathImage)
    buf = io.BytesIO()
    img.save(buf)
    return buf.getvalue().decode("utf-8")


def invoice_payload(invoice: Invoice, settings: BillingSettings, *, include_user: bool = False) -> dict:
    refresh_status(invoice)
    due_cents = amount_due(invoice)
    link = venmo_link(settings.venmo_handle, due_cents, invoice.id)
    data = {
        "id": invoice.id,
        "application_id": invoice.application_id,
        "status": invoice.status,
        "fee_type": invoice.fee_type,
        "fee_percent": invoice.fee_percent,
        "first_month_salary_cents": invoice.first_month_salary_cents,
        "amount_cents": invoice.amount_cents,
        "discount_cents": invoice.discount_cents,
        "amount_due_cents": due_cents,
        "installment_count": invoice.installment_count,
        "installment_cents": (due_cents // invoice.installment_count) if invoice.installment_count else None,
        "terms_version": invoice.terms_version,
        "due_at": _aware(invoice.due_at).isoformat() if invoice.due_at else None,
        "payment_reference": invoice.payment_reference,
        "payment_claimed_at": invoice.payment_claimed_at.isoformat() if invoice.payment_claimed_at else None,
        "paid_at": invoice.paid_at.isoformat() if invoice.paid_at else None,
        "staff_note": invoice.staff_note,
        "created_at": invoice.created_at.isoformat() if invoice.created_at else None,
        "venmo_handle": settings.venmo_handle,
        "venmo_link": link,
        "venmo_qr_svg": qr_svg(link),
        "zelle_destination": settings.zelle_destination,
        "zelle_memo": f"SierraX-RaptorScout {invoice.id}",
    }
    if include_user:
        data["user_id"] = invoice.user_id
    return data


def create_invoice(
    db: Session,
    user: User,
    application_id: str,
    salary_cents: int | None,
    *,
    allow_missing_salary: bool = False,
) -> Invoice | None:
    settings = get_settings_row(db)
    if not settings.enabled:
        return None
    existing = db.query(Invoice).filter(Invoice.application_id == application_id).one_or_none()
    if existing:
        return existing
    if settings.fee_type == "percent" and not salary_cents:
        if not allow_missing_salary:
            raise ValueError("First-month salary is required for a percent fee")
        invoice = Invoice(
            user_id=user.id,
            application_id=application_id,
            status="needs_salary",
            fee_type=settings.fee_type,
            fee_percent=settings.fee_percent,
            first_month_salary_cents=None,
            amount_cents=0,
            installment_count=settings.installment_count,
            terms_version=settings.terms_version,
            due_at=utcnow() + timedelta(days=settings.grace_days),
        )
        db.add(invoice)
        db.flush()
        return invoice
    amount = fee_amount(settings, salary_cents)
    invoice = Invoice(
        user_id=user.id,
        application_id=application_id,
        status="outstanding",
        fee_type=settings.fee_type,
        fee_percent=settings.fee_percent,
        first_month_salary_cents=salary_cents,
        amount_cents=amount,
        installment_count=settings.installment_count,
        terms_version=settings.terms_version,
        due_at=utcnow() + timedelta(days=settings.grace_days),
    )
    db.add(invoice)
    db.flush()
    return invoice
