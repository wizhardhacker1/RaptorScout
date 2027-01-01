import csv
import io
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.audit import audit
from app.db import get_db
from app.deps import client_ip, get_current_user, require_admin, require_csrf, require_mfa, require_staff, staff_role
from app.models import Application, Invoice, User
from app.schemas import BillingSettingsIn, HiredIn, InvoiceActionIn, PaymentClaimIn
from app.services.billing import (
    OPEN_STATUSES,
    billing_warning,
    create_invoice,
    fee_amount,
    get_settings_row,
    invoice_payload,
    normalize_venmo,
    normalize_zelle,
    refresh_status,
    terms_payload,
    user_accepted,
)
from app.services.notify import push_notification

router = APIRouter(tags=["billing"])


def _invoice_or_404(db: Session, invoice_id: str) -> Invoice:
    invoice = db.get(Invoice, invoice_id)
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return refresh_status(invoice)


@router.get("/billing/terms")
def billing_terms(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = get_settings_row(db)
    payload = terms_payload(row)
    payload["accepted"] = user_accepted(user, row) if row.enabled else True
    payload["accepted_at"] = user.billing_terms_accepted_at.isoformat() if user.billing_terms_accepted_at else None
    return payload


@router.post("/billing/terms/accept")
def accept_terms(
    request: Request,
    user: User = Depends(require_mfa),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    row = get_settings_row(db)
    if not row.enabled:
        raise HTTPException(status_code=400, detail="Billing is not enabled")
    user.billing_terms_version = row.terms_version
    user.billing_terms_accepted_at = datetime.now(timezone.utc)
    audit(db, "billing_terms_accepted", f"version {row.terms_version}", user.id, client_ip(request))
    db.commit()
    return {"accepted": True, "terms_version": row.terms_version}


@router.get("/billing")
def billing_home(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = get_settings_row(db)
    invoices = db.query(Invoice).filter(Invoice.user_id == user.id).order_by(Invoice.created_at.desc()).all()
    warning = billing_warning(db, user)
    db.commit()
    return {
        "terms": terms_payload(row),
        "accepted": user_accepted(user, row) if row.enabled else True,
        "warning": warning,
        "invoices": [invoice_payload(invoice, row) for invoice in invoices],
    }


@router.post("/applications/{application_id}/hired")
def mark_hired(
    application_id: str,
    payload: HiredIn,
    request: Request,
    user: User = Depends(require_mfa),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    app = db.get(Application, application_id)
    if not app or app.user_id != user.id:
        raise HTTPException(status_code=404, detail="Application not found")
    from app.routers.applications import _limit_hired
    from app.services.outcomes import InvalidTransition, record_status

    if app.status != "hired":
        try:
            record_status(db, user, app, "hired", "manual")
        except InvalidTransition as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        _limit_hired(user.id)
    settings = get_settings_row(db)
    if settings.enabled and not user_accepted(user, settings):
        raise HTTPException(status_code=400, detail="Accept the current billing terms before marking hired")
    invoice = None
    try:
        invoice = create_invoice(db, user, app.id, payload.first_month_salary_cents)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    audit(db, "application_hired", app.id, user.id, client_ip(request))
    if invoice:
        audit(db, "invoice_created", invoice.id, user.id, client_ip(request))
        push_notification(
            db,
            user.id,
            "Success fee invoice",
            "An invoice is ready. Auto-apply stays on during the grace period and pauses if the invoice becomes overdue.",
            "billing",
        )
    db.commit()
    return {
        "application_id": app.id,
        "status": app.status,
        "invoice": invoice_payload(invoice, settings) if invoice else None,
    }


@router.post("/billing/invoices/{invoice_id}/salary")
def submit_salary(
    invoice_id: str,
    payload: HiredIn,
    request: Request,
    user: User = Depends(require_mfa),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    invoice = _invoice_or_404(db, invoice_id)
    if invoice.user_id != user.id:
        raise HTTPException(status_code=404, detail="Invoice not found")
    if invoice.status != "needs_salary":
        raise HTTPException(status_code=400, detail="This invoice does not need a salary")
    if not payload.first_month_salary_cents:
        raise HTTPException(status_code=400, detail="First-month salary is required")
    settings = get_settings_row(db)
    try:
        amount = fee_amount(settings, payload.first_month_salary_cents)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    invoice.first_month_salary_cents = payload.first_month_salary_cents
    invoice.amount_cents = amount
    invoice.status = "outstanding"
    invoice.due_at = datetime.now(timezone.utc) + timedelta(days=settings.grace_days)
    audit(db, "invoice_salary_submitted", invoice.id, user.id, client_ip(request))
    db.commit()
    return invoice_payload(invoice, settings)


@router.post("/billing/invoices/{invoice_id}/sent")
def claim_payment(
    invoice_id: str,
    payload: PaymentClaimIn,
    request: Request,
    user: User = Depends(require_mfa),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    invoice = _invoice_or_404(db, invoice_id)
    if invoice.user_id != user.id:
        raise HTTPException(status_code=404, detail="Invoice not found")
    if invoice.status not in {"outstanding", "overdue", "disputed", "payment_sent"}:
        raise HTTPException(status_code=400, detail="This invoice is not awaiting payment")
    invoice.status = "payment_sent"
    invoice.payment_reference = payload.reference.strip()
    invoice.payment_claimed_at = datetime.now(timezone.utc)
    audit(db, "invoice_payment_claimed", invoice.id, user.id, client_ip(request))
    db.commit()
    return invoice_payload(invoice, get_settings_row(db))


@router.post("/admin/billing/invoice-hired")
def invoice_hired_users(
    request: Request,
    staff: User = Depends(require_admin),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    settings = get_settings_row(db)
    if not settings.enabled:
        raise HTTPException(status_code=400, detail="Billing is not enabled")
    hired = db.query(Application).filter(Application.status == "hired").all()
    created = []
    skipped_no_terms = []
    skipped_existing = 0
    skipped_salary = []
    for app in hired:
        user = db.get(User, app.user_id)
        if not user or not user_accepted(user, settings):
            skipped_no_terms.append(app.id)
            continue
        existing = db.query(Invoice).filter(Invoice.application_id == app.id).one_or_none()
        if existing:
            skipped_existing += 1
            continue
        invoice = create_invoice(db, user, app.id, None, allow_missing_salary=True)
        if invoice:
            created.append(invoice.id)
            audit(db, "invoice_created", f"{invoice.id} {invoice.status}", user.id, client_ip(request), actor=staff.email)
            if invoice.status == "needs_salary":
                skipped_salary.append(app.id)
    audit(
        db,
        "billing_retro_invoices",
        f"created={len(created)} skipped_no_terms={len(skipped_no_terms)}",
        staff.id,
        client_ip(request),
        actor=staff.email,
    )
    db.commit()
    return {
        "created": created,
        "skipped_no_terms": skipped_no_terms,
        "skipped_existing": skipped_existing,
        "skipped_missing_salary": skipped_salary,
    }


@router.get("/admin/billing/settings")
def admin_billing_settings(staff: User = Depends(require_staff), db: Session = Depends(get_db)):
    payload = terms_payload(get_settings_row(db))
    payload["staff_role"] = staff_role(staff)
    return payload


@router.put("/admin/billing/settings")
def update_billing_settings(
    payload: BillingSettingsIn,
    request: Request,
    staff: User = Depends(require_admin),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    if payload.fee_type == "flat" and not payload.fee_flat_cents:
        raise HTTPException(status_code=400, detail="Set a flat fee amount")
    if payload.fee_type == "percent" and not payload.fee_percent:
        raise HTTPException(status_code=400, detail="Set a percent fee")
    try:
        venmo = normalize_venmo(payload.venmo_handle)
        zelle = normalize_zelle(payload.zelle_destination)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    row = get_settings_row(db)
    fee_changed = (
        row.fee_type != payload.fee_type
        or row.fee_flat_cents != (payload.fee_flat_cents if payload.fee_type == "flat" else None)
        or row.fee_percent != (payload.fee_percent if payload.fee_type == "percent" else None)
        or row.grace_days != payload.grace_days
        or row.installment_count != payload.installment_count
    )
    was_enabled = row.enabled
    row.enabled = True
    row.fee_type = payload.fee_type
    row.fee_flat_cents = payload.fee_flat_cents if payload.fee_type == "flat" else None
    row.fee_percent = payload.fee_percent if payload.fee_type == "percent" else None
    row.grace_days = payload.grace_days
    row.installment_count = payload.installment_count
    row.venmo_handle = venmo
    row.zelle_destination = zelle
    if was_enabled and fee_changed:
        row.terms_version = (row.terms_version or 1) + 1
    audit(db, "billing_settings_updated", f"{payload.fee_type} version {row.terms_version}", staff.id, client_ip(request), actor=staff.email)
    db.commit()
    return terms_payload(row)


def _csv_cell(value: str) -> str:
    text = str(value or "")
    if text[:1] in {"=", "+", "-", "@"}:
        return "'" + text
    return text


def _filtered_invoices(db: Session, status: str, q: str) -> list[Invoice]:
    if status and status not in {"outstanding", "paid", "overdue", "payment_sent", "disputed", "waived"}:
        raise HTTPException(status_code=400, detail="Unknown invoice status")
    rows = db.query(Invoice).order_by(Invoice.created_at.desc()).limit(500).all()
    for invoice in rows:
        refresh_status(invoice)
    if status == "outstanding":
        rows = [invoice for invoice in rows if invoice.status in {"outstanding", "payment_sent"}]
    elif status:
        rows = [invoice for invoice in rows if invoice.status == status]
    if q:
        needle = q.strip().lower()
        users = {user.id: user for user in db.query(User).filter(User.id.in_({invoice.user_id for invoice in rows} or {""})).all()}
        rows = [
            invoice
            for invoice in rows
            if needle in invoice.id.lower()
            or needle in (users.get(invoice.user_id).email.lower() if users.get(invoice.user_id) else "")
        ]
    return rows


@router.get("/admin/billing/invoices")
def admin_invoices(
    status: str = Query(default="", max_length=20),
    q: str = Query(default="", max_length=200),
    staff: User = Depends(require_staff),
    db: Session = Depends(get_db),
):
    settings = get_settings_row(db)
    rows = _filtered_invoices(db, status, q)
    db.commit()
    users = {user.id: user.email for user in db.query(User).filter(User.id.in_({invoice.user_id for invoice in rows} or {""})).all()}
    return {
        "staff_role": staff_role(staff),
        "invoices": [{**invoice_payload(invoice, settings, include_user=True), "email": users.get(invoice.user_id, "")} for invoice in rows],
    }


@router.get("/admin/billing/invoices.csv")
def admin_invoices_csv(
    status: str = Query(default="", max_length=20),
    q: str = Query(default="", max_length=200),
    staff: User = Depends(require_staff),
    db: Session = Depends(get_db),
):
    rows = _filtered_invoices(db, status, q)
    db.commit()
    users = {user.id: user.email for user in db.query(User).filter(User.id.in_({invoice.user_id for invoice in rows} or {""})).all()}
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["invoice_id", "email", "status", "amount_due_cents", "due_at", "payment_reference"])
    for invoice in rows:
        writer.writerow(
            [
                invoice.id,
                _csv_cell(users.get(invoice.user_id, "")),
                invoice.status,
                max(0, invoice.amount_cents - invoice.discount_cents),
                invoice.due_at.isoformat() if invoice.due_at else "",
                _csv_cell(invoice.payment_reference),
            ]
        )
    audit(db, "billing_csv_exported", status or "all", staff.id, actor=staff.email)
    db.commit()
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=invoices.csv"},
    )


def _staff_invoice(db: Session, invoice_id: str) -> Invoice:
    return _invoice_or_404(db, invoice_id)


@router.post("/admin/billing/invoices/{invoice_id}/paid")
def mark_paid(
    invoice_id: str,
    payload: InvoiceActionIn,
    request: Request,
    staff: User = Depends(require_staff),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    invoice = _staff_invoice(db, invoice_id)
    if invoice.status in {"paid", "waived", "needs_salary"}:
        raise HTTPException(status_code=400, detail="Invoice is already closed")
    invoice.status = "paid"
    invoice.paid_at = datetime.now(timezone.utc)
    invoice.staff_note = payload.note
    audit(db, "invoice_paid", invoice.id, invoice.user_id, client_ip(request), actor=staff.email)
    db.commit()
    return invoice_payload(invoice, get_settings_row(db), include_user=True)


@router.post("/admin/billing/invoices/{invoice_id}/disputed")
def mark_disputed(
    invoice_id: str,
    payload: InvoiceActionIn,
    request: Request,
    staff: User = Depends(require_staff),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    invoice = _staff_invoice(db, invoice_id)
    if invoice.status in {"paid", "waived"}:
        raise HTTPException(status_code=400, detail="Invoice is already closed")
    invoice.status = "disputed"
    invoice.staff_note = payload.note
    audit(db, "invoice_disputed", invoice.id, invoice.user_id, client_ip(request), actor=staff.email)
    db.commit()
    return invoice_payload(invoice, get_settings_row(db), include_user=True)


@router.post("/admin/billing/invoices/{invoice_id}/waive")
def waive_invoice(
    invoice_id: str,
    payload: InvoiceActionIn,
    request: Request,
    staff: User = Depends(require_admin),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    invoice = _staff_invoice(db, invoice_id)
    invoice.status = "waived"
    invoice.staff_note = payload.note
    audit(db, "invoice_waived", invoice.id, invoice.user_id, client_ip(request), actor=staff.email)
    db.commit()
    return invoice_payload(invoice, get_settings_row(db), include_user=True)


@router.post("/admin/billing/invoices/{invoice_id}/discount")
def discount_invoice(
    invoice_id: str,
    payload: InvoiceActionIn,
    request: Request,
    staff: User = Depends(require_admin),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    invoice = _staff_invoice(db, invoice_id)
    if payload.discount_cents is None:
        raise HTTPException(status_code=400, detail="Set a discount")
    if payload.discount_cents > invoice.amount_cents:
        raise HTTPException(status_code=400, detail="Discount cannot exceed the invoice amount")
    if invoice.status in {"paid", "waived"}:
        raise HTTPException(status_code=400, detail="Invoice is already closed")
    invoice.discount_cents = payload.discount_cents
    invoice.staff_note = payload.note
    audit(db, "invoice_discounted", f"{invoice.id} {payload.discount_cents}", invoice.user_id, client_ip(request), actor=staff.email)
    db.commit()
    return invoice_payload(invoice, get_settings_row(db), include_user=True)
