"""Anonymous endpoints used by the public website."""
from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Request, UploadFile
from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..mailer import acknowledge, notify_team
from ..models import Application, Job, Lead, Product, Service, SiteSetting, Testimonial
from ..ratelimit import limit
from ..schemas import DemoIn, JobOut, LeadIn, ProductOut, ServiceOut, TestimonialOut, clean_phone
from ..security import client_ip
from ..uploads import save_resume

router = APIRouter(prefix="/api/public", tags=["public"])

@router.get("/site")
def site(db: Session = Depends(get_db)):
    """One call for everything the shared header/footer and home page need."""
    settings = {s.key: s.value for s in db.scalars(select(SiteSetting))}
    services = db.scalars(select(Service).where(Service.is_active).order_by(Service.sort_order, Service.id))
    testimonials = db.scalars(select(Testimonial).where(Testimonial.is_active)
                              .order_by(Testimonial.sort_order, Testimonial.id))
    products = db.scalars(select(Product).where(Product.is_active).order_by(Product.sort_order, Product.id))
    return {
        "settings": settings,
        "services": [ServiceOut.model_validate(s).model_dump() for s in services],
        "testimonials": [TestimonialOut.model_validate(t).model_dump() for t in testimonials],
        "products": [{"id": p.id, "slug": p.slug, "name": p.name, "short_desc": p.short_desc,
                      "image": p.image} for p in products],
    }


@router.get("/products", response_model=list[ProductOut])
def products(db: Session = Depends(get_db)):
    return db.scalars(select(Product).where(Product.is_active).order_by(Product.sort_order, Product.id)).all()


@router.get("/products/{slug}", response_model=ProductOut)
def product(slug: str, db: Session = Depends(get_db)):
    p = db.scalar(select(Product).where(Product.slug == slug, Product.is_active))
    if not p:
        raise HTTPException(404, "Product not found")
    return p


@router.get("/jobs", response_model=list[JobOut])
def jobs(db: Session = Depends(get_db)):
    return db.scalars(select(Job).where(Job.is_open).order_by(Job.created_at.desc())).all()


def _lead_mail(lead: Lead, product_name: str | None) -> str:
    lines = [f"Type: {lead.kind}", f"Name: {lead.name}", f"Email: {lead.email}", f"Phone: {lead.phone}",
             f"Company: {lead.company or '-'}"]
    if product_name:
        lines.append(f"Product: {product_name}")
    if lead.preferred_date:
        lines.append(f"Preferred: {lead.preferred_date} {lead.preferred_slot}")
    lines += ["", lead.message or "(no message)"]
    return "\n".join(lines)


def _create_lead(kind: str, data: LeadIn, request: Request, bg: BackgroundTasks, db: Session):
    if data.website:  # honeypot tripped: pretend success, store nothing
        return {"ok": True}
    product_name = None
    if data.product_id:
        p = db.get(Product, data.product_id)
        if not p:
            raise HTTPException(422, "Unknown product")
        product_name = p.name
    lead = Lead(kind=kind, ip=client_ip(request),
                **data.model_dump(exclude={"website"}))
    db.add(lead)
    db.commit()
    label = "demo request" if kind == "demo" else "enquiry"
    bg.add_task(notify_team, f"New {label}: {lead.name}" + (f" – {product_name}" if product_name else ""),
                _lead_mail(lead, product_name), lead.email)
    bg.add_task(acknowledge, lead.email, lead.name, label)
    return {"ok": True, "id": lead.id}


@router.post("/contact", dependencies=[Depends(limit("form", 5, 600))])
def contact(data: LeadIn, request: Request, bg: BackgroundTasks, db: Session = Depends(get_db)):
    return _create_lead("contact", data, request, bg, db)


@router.post("/demo", dependencies=[Depends(limit("form", 5, 600))])
def demo(data: DemoIn, request: Request, bg: BackgroundTasks, db: Session = Depends(get_db)):
    return _create_lead("demo", data, request, bg, db)


@router.post("/apply", dependencies=[Depends(limit("apply", 3, 900))])
async def apply(request: Request, bg: BackgroundTasks, db: Session = Depends(get_db),
                name: str = Form(..., min_length=2, max_length=120),
                email: str = Form(..., max_length=160),
                phone: str = Form(...),
                job_id: int | None = Form(None),
                experience_years: str = Form("", max_length=20),
                linkedin: str = Form("", max_length=300),
                cover_note: str = Form("", max_length=4000),
                website: str = Form(""),  # honeypot
                resume: UploadFile = File(...)):
    if website:
        return {"ok": True}
    try:
        email = TypeAdapter(EmailStr).validate_python(email.strip())
        phone = clean_phone(phone)
    except (ValidationError, ValueError) as e:
        raise HTTPException(422, str(e).splitlines()[-1] if isinstance(e, ValidationError) else str(e))
    if linkedin and not linkedin.startswith(("https://", "http://")):
        raise HTTPException(422, "LinkedIn/portfolio must be a full URL")
    job = None
    if job_id:
        job = db.get(Job, job_id)
        if not job or not job.is_open:
            raise HTTPException(422, "This position is no longer open")

    rel, original = await save_resume(resume)
    app_ = Application(job_id=job.id if job else None, name=name.strip(), email=email, phone=phone,
                       experience_years=experience_years.strip(), linkedin=linkedin.strip(),
                       cover_note=cover_note.strip(), resume_path=rel, resume_name=original,
                       ip=client_ip(request))
    db.add(app_)
    db.commit()
    role = job.title if job else "General application"
    bg.add_task(notify_team, f"New job application: {app_.name} – {role}",
                f"Position: {role}\nName: {app_.name}\nEmail: {email}\nPhone: {phone}\n"
                f"Experience: {app_.experience_years or '-'}\nLinkedIn: {app_.linkedin or '-'}\n\n"
                f"{app_.cover_note}\n\nResume is available in the admin panel.", email)
    bg.add_task(acknowledge, email, app_.name, "job application")
    return {"ok": True, "id": app_.id}
