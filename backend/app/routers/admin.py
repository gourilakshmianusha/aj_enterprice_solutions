"""Staff-only endpoints. Every route requires a valid session; writes also require the CSRF header."""
import csv
import io
import re
from datetime import date, datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from ..db import get_db
from ..models import (Application, AuditLog, Job, Lead, Product, Service, SiteSetting, Testimonial,
                      User)
from ..schemas import (ApplicationOut, ApplicationUpdate, JobIn, JobOut, LeadOut, LeadUpdate,
                       ProductIn, ProductOut, ServiceIn, ServiceOut, TestimonialIn, TestimonialOut,
                       UserIn, UserOut)
from ..security import audit, current_user, hash_password, require_admin
from ..uploads import delete_resume, resume_abspath, save_image

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(current_user)])


# ---------------------------------------------------------------- helpers
def _csv_safe(v: Any) -> str:
    """Block CSV formula injection (=, @, +cmd...) without mangling phone numbers like +91 98450..."""
    s = "" if v is None else str(v)
    if s[:1] in ("=", "@", "\t", "\r") or (s[:1] in ("+", "-") and not re.fullmatch(r"[+\-][0-9 \-]+", s)):
        return "'" + s
    return s


def _csv_response(filename: str, header: list[str], rows) -> StreamingResponse:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(header)
    for r in rows:
        w.writerow([_csv_safe(c) for c in r])
    data = "﻿" + buf.getvalue()  # BOM so Excel opens UTF-8 correctly
    return StreamingResponse(iter([data]), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="{filename}"'})


def _get_or_404(db: Session, model, id_: int):
    obj = db.get(model, id_)
    if not obj:
        raise HTTPException(404, f"{model.__name__} not found")
    return obj


def _commit(db: Session, what: str = "record") -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, f"A {what} with that slug/username already exists")


# ---------------------------------------------------------------- dashboard
@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db)):
    since = datetime.now(timezone.utc) - timedelta(days=30)
    count = lambda q: db.scalar(q) or 0  # noqa: E731
    by_day = db.execute(
        select(func.date(Lead.created_at).label("d"), Lead.kind, func.count())
        .where(Lead.created_at >= since).group_by("d", Lead.kind).order_by("d")).all()
    days = [(date.today() - timedelta(days=i)) for i in range(29, -1, -1)]
    series = {d.isoformat(): {"contact": 0, "demo": 0} for d in days}
    for d, kind, n in by_day:
        key = d if isinstance(d, str) else (d.isoformat() if d else None)  # SQLite returns text
        if key in series:
            series[key][kind] = n
    top_products = db.execute(
        select(Product.name, func.count(Lead.id)).join(Lead, Lead.product_id == Product.id)
        .where(Lead.kind == "demo").group_by(Product.name).order_by(func.count(Lead.id).desc()).limit(5)).all()
    recent_leads = db.scalars(select(Lead).options(joinedload(Lead.product))
                              .order_by(Lead.created_at.desc()).limit(6)).all()
    recent_apps = db.scalars(select(Application).options(joinedload(Application.job))
                             .order_by(Application.created_at.desc()).limit(6)).all()
    return {
        "counts": {
            "new_enquiries": count(select(func.count()).where(Lead.kind == "contact", Lead.status == "new")),
            "new_demos": count(select(func.count()).where(Lead.kind == "demo", Lead.status == "new")),
            "scheduled_demos": count(select(func.count()).where(Lead.kind == "demo", Lead.status == "scheduled")),
            "new_applications": count(select(func.count()).where(Application.status == "new")),
            "leads_30d": count(select(func.count()).where(Lead.created_at >= since)),
            "applications_30d": count(select(func.count()).where(Application.created_at >= since)),
            "open_jobs": count(select(func.count()).select_from(Job).where(Job.is_open)),
            "products": count(select(func.count()).select_from(Product).where(Product.is_active)),
        },
        "series": [{"date": k, **v} for k, v in series.items()],
        "top_products": [{"name": n, "count": c} for n, c in top_products],
        "recent_leads": [_lead_out(l) for l in recent_leads],
        "recent_applications": [_app_out(a) for a in recent_apps],
    }


# ---------------------------------------------------------------- leads
def _lead_out(l: Lead) -> dict:
    o = LeadOut.model_validate(l)
    o.product_name = l.product.name if l.product else None
    return o.model_dump()


def _lead_query(kind, status, q, date_from, date_to):
    stmt = select(Lead).options(joinedload(Lead.product))
    if kind:
        stmt = stmt.where(Lead.kind == kind)
    if status:
        stmt = stmt.where(Lead.status == status)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Lead.name.ilike(like), Lead.email.ilike(like), Lead.phone.ilike(like),
                              Lead.company.ilike(like), Lead.message.ilike(like)))
    if date_from:
        stmt = stmt.where(func.date(Lead.created_at) >= date_from)
    if date_to:
        stmt = stmt.where(func.date(Lead.created_at) <= date_to)
    return stmt


@router.get("/leads")
def list_leads(db: Session = Depends(get_db), kind: str | None = None, status: str | None = None,
               q: str | None = Query(None, max_length=100), date_from: date | None = None,
               date_to: date | None = None, page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=200)):
    stmt = _lead_query(kind, status, q, date_from, date_to)
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
    rows = db.scalars(stmt.order_by(Lead.created_at.desc()).offset((page - 1) * size).limit(size)).all()
    return {"items": [_lead_out(l) for l in rows], "total": total, "page": page, "size": size}


@router.get("/leads/export.csv")
def export_leads(db: Session = Depends(get_db), kind: str | None = None, status: str | None = None,
                 q: str | None = None, date_from: date | None = None, date_to: date | None = None):
    rows = db.scalars(_lead_query(kind, status, q, date_from, date_to).order_by(Lead.created_at.desc())).all()
    return _csv_response(f"leads-{date.today()}.csv",
                         ["ID", "Type", "Date", "Name", "Email", "Phone", "Company", "Product",
                          "Preferred date", "Slot", "Status", "Message", "Notes"],
                         ([l.id, l.kind, l.created_at.strftime("%Y-%m-%d %H:%M"), l.name, l.email, l.phone,
                           l.company, l.product.name if l.product else "", l.preferred_date or "",
                           l.preferred_slot, l.status, l.message, l.notes] for l in rows))


@router.patch("/leads/{lead_id}")
def update_lead(lead_id: int, data: LeadUpdate, request: Request, db: Session = Depends(get_db),
                user: User = Depends(current_user)):
    lead = _get_or_404(db, Lead, lead_id)
    changes = data.model_dump(exclude_unset=True)
    for k, v in changes.items():
        setattr(lead, k, v)
    audit(db, request, user, "update", "lead", lead.id, ", ".join(f"{k}={v}" for k, v in changes.items()
                                                                  if k != "notes"))
    db.commit()
    db.refresh(lead)
    return _lead_out(lead)


@router.delete("/leads/{lead_id}")
def delete_lead(lead_id: int, request: Request, db: Session = Depends(get_db),
                user: User = Depends(require_admin)):
    lead = _get_or_404(db, Lead, lead_id)
    audit(db, request, user, "delete", "lead", lead.id, f"{lead.name} <{lead.email}>")
    db.delete(lead)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- applications
def _app_out(a: Application) -> dict:
    o = ApplicationOut.model_validate(a)
    o.job_title = a.job.title if a.job else None
    o.has_resume = bool(a.resume_path)
    return o.model_dump()


def _app_query(job_id, status, q):
    stmt = select(Application).options(joinedload(Application.job))
    if job_id:
        stmt = stmt.where(Application.job_id == job_id)
    if status:
        stmt = stmt.where(Application.status == status)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Application.name.ilike(like), Application.email.ilike(like),
                              Application.phone.ilike(like)))
    return stmt


@router.get("/applications")
def list_applications(db: Session = Depends(get_db), job_id: int | None = None, status: str | None = None,
                      q: str | None = Query(None, max_length=100), page: int = Query(1, ge=1),
                      size: int = Query(20, ge=1, le=200)):
    stmt = _app_query(job_id, status, q)
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
    rows = db.scalars(stmt.order_by(Application.created_at.desc()).offset((page - 1) * size).limit(size)).all()
    return {"items": [_app_out(a) for a in rows], "total": total, "page": page, "size": size}


@router.get("/applications/export.csv")
def export_applications(db: Session = Depends(get_db), job_id: int | None = None, status: str | None = None,
                        q: str | None = None):
    rows = db.scalars(_app_query(job_id, status, q).order_by(Application.created_at.desc())).all()
    return _csv_response(f"applications-{date.today()}.csv",
                         ["ID", "Date", "Position", "Name", "Email", "Phone", "Experience", "LinkedIn",
                          "Status", "Cover note", "Notes"],
                         ([a.id, a.created_at.strftime("%Y-%m-%d %H:%M"), a.job.title if a.job else "General",
                           a.name, a.email, a.phone, a.experience_years, a.linkedin, a.status, a.cover_note,
                           a.notes] for a in rows))


@router.get("/applications/{app_id}/resume")
def download_resume(app_id: int, request: Request, db: Session = Depends(get_db),
                    user: User = Depends(current_user)):
    a = _get_or_404(db, Application, app_id)
    path = resume_abspath(a.resume_path)
    if not path:
        raise HTTPException(404, "Resume file not found")
    audit(db, request, user, "download_resume", "application", a.id)
    db.commit()
    return FileResponse(path, filename=a.resume_name or path.name,
                        headers={"X-Content-Type-Options": "nosniff"})


@router.patch("/applications/{app_id}")
def update_application(app_id: int, data: ApplicationUpdate, request: Request,
                       db: Session = Depends(get_db), user: User = Depends(current_user)):
    a = _get_or_404(db, Application, app_id)
    changes = data.model_dump(exclude_unset=True)
    for k, v in changes.items():
        setattr(a, k, v)
    audit(db, request, user, "update", "application", a.id,
          ", ".join(f"{k}={v}" for k, v in changes.items() if k != "notes"))
    db.commit()
    db.refresh(a)
    return _app_out(a)


@router.delete("/applications/{app_id}")
def delete_application(app_id: int, request: Request, db: Session = Depends(get_db),
                       user: User = Depends(require_admin)):
    a = _get_or_404(db, Application, app_id)
    delete_resume(a.resume_path)
    audit(db, request, user, "delete", "application", a.id, f"{a.name} <{a.email}>")
    db.delete(a)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- generic content CRUD
def _crud(path: str, model, schema_in: type[BaseModel], schema_out: type[BaseModel], order_by):
    entity = path.rstrip("s")

    @router.get(f"/{path}", response_model=list[schema_out], name=f"list_{path}")
    def _list(db: Session = Depends(get_db)):
        return db.scalars(select(model).order_by(*order_by)).all()

    @router.post(f"/{path}", response_model=schema_out, status_code=201, name=f"create_{path}")
    def _create(data: schema_in, request: Request, db: Session = Depends(get_db),  # type: ignore[valid-type]
                user: User = Depends(current_user)):
        obj = model(**data.model_dump())
        db.add(obj)
        _commit(db, entity)
        audit(db, request, user, "create", entity, obj.id, getattr(obj, "name", None) or getattr(obj, "title", ""))
        db.commit()
        return obj

    @router.put(f"/{path}/{{item_id}}", response_model=schema_out, name=f"update_{path}")
    def _update(item_id: int, data: schema_in, request: Request,  # type: ignore[valid-type]
                db: Session = Depends(get_db), user: User = Depends(current_user)):
        obj = _get_or_404(db, model, item_id)
        for k, v in data.model_dump().items():
            setattr(obj, k, v)
        _commit(db, entity)
        audit(db, request, user, "update", entity, obj.id)
        db.commit()
        return obj

    @router.delete(f"/{path}/{{item_id}}", name=f"delete_{path}")
    def _delete(item_id: int, request: Request, db: Session = Depends(get_db),
                user: User = Depends(current_user)):
        obj = _get_or_404(db, model, item_id)
        audit(db, request, user, "delete", entity, obj.id, getattr(obj, "name", None) or getattr(obj, "title", ""))
        db.delete(obj)
        db.commit()
        return {"ok": True}


_crud("products", Product, ProductIn, ProductOut, (Product.sort_order, Product.id))
_crud("services", Service, ServiceIn, ServiceOut, (Service.sort_order, Service.id))
_crud("testimonials", Testimonial, TestimonialIn, TestimonialOut, (Testimonial.sort_order, Testimonial.id))
_crud("jobs", Job, JobIn, JobOut, (Job.is_open.desc(), Job.created_at.desc()))


@router.post("/upload-image")
async def upload_image(request: Request, file: UploadFile = File(...), db: Session = Depends(get_db),
                       user: User = Depends(current_user)):
    url = await save_image(file)
    audit(db, request, user, "upload", "image", "", url)
    db.commit()
    return {"url": url}


# ---------------------------------------------------------------- settings
@router.get("/settings")
def get_settings_(db: Session = Depends(get_db)):
    return {s.key: s.value for s in db.scalars(select(SiteSetting).order_by(SiteSetting.key))}


@router.put("/settings")
def put_settings(data: dict[str, str], request: Request, db: Session = Depends(get_db),
                 user: User = Depends(require_admin)):
    for k, v in data.items():
        if len(k) > 60 or not k.replace("_", "").isalnum():
            raise HTTPException(422, f"Invalid setting key: {k}")
        if len(v) > 5000:
            raise HTTPException(422, f"Value too long for {k}")
        row = db.get(SiteSetting, k)
        if row:
            row.value = v
        else:
            db.add(SiteSetting(key=k, value=v))
    audit(db, request, user, "update", "settings", "", ", ".join(data.keys()))
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- users (admin only)
@router.get("/users", response_model=list[UserOut], dependencies=[Depends(require_admin)])
def list_users(db: Session = Depends(get_db)):
    return db.scalars(select(User).order_by(User.id)).all()


@router.post("/users", response_model=UserOut, status_code=201)
def create_user(data: UserIn, request: Request, db: Session = Depends(get_db),
                user: User = Depends(require_admin)):
    if not data.password:
        raise HTTPException(422, "Password is required (min 10 characters)")
    u = User(username=data.username, email=data.email, full_name=data.full_name, role=data.role,
             is_active=data.is_active, password_hash=hash_password(data.password))
    db.add(u)
    _commit(db, "user")
    audit(db, request, user, "create", "user", u.id, f"{u.username} ({u.role})")
    db.commit()
    return u


@router.put("/users/{user_id}", response_model=UserOut)
def update_user(user_id: int, data: UserIn, request: Request, db: Session = Depends(get_db),
                user: User = Depends(require_admin)):
    u = _get_or_404(db, User, user_id)
    if u.id == user.id and (data.role != "admin" or not data.is_active):
        raise HTTPException(400, "You cannot demote or deactivate your own account")
    u.username, u.email, u.full_name = data.username, data.email, data.full_name
    if u.role != data.role or u.is_active != data.is_active:
        u.token_version += 1  # force re-login with new permissions
    u.role, u.is_active = data.role, data.is_active
    if data.password:
        u.password_hash = hash_password(data.password)
        u.token_version += 1
        u.locked_until, u.failed_logins = None, 0
    _commit(db, "user")
    audit(db, request, user, "update", "user", u.id, f"role={u.role} active={u.is_active}"
          + (" password-reset" if data.password else ""))
    db.commit()
    return u


@router.delete("/users/{user_id}")
def delete_user(user_id: int, request: Request, db: Session = Depends(get_db),
                user: User = Depends(require_admin)):
    u = _get_or_404(db, User, user_id)
    if u.id == user.id:
        raise HTTPException(400, "You cannot delete your own account")
    audit(db, request, user, "delete", "user", u.id, u.username)
    db.delete(u)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- audit log (admin only)
@router.get("/audit", dependencies=[Depends(require_admin)])
def audit_log(db: Session = Depends(get_db), page: int = Query(1, ge=1), size: int = Query(50, ge=1, le=200)):
    total = db.scalar(select(func.count()).select_from(AuditLog))
    rows = db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).offset((page - 1) * size).limit(size)).all()
    return {"items": [{"id": r.id, "at": r.created_at, "user": r.username, "action": r.action,
                       "entity": r.entity, "entity_id": r.entity_id, "detail": r.detail, "ip": r.ip}
                      for r in rows], "total": total, "page": page, "size": size}
