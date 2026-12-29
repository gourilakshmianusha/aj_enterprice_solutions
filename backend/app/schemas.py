"""Request/response models (validation lives here)."""
import re
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

PHONE_RE = re.compile(r"^\+?[0-9][0-9 \-]{6,18}$")
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

LEAD_STATUSES = ("new", "contacted", "scheduled", "won", "closed")
APP_STATUSES = ("new", "shortlisted", "interview", "offered", "hired", "rejected")
ROLES = ("admin", "editor")


def clean_slug(v: str) -> str:
    v = (v or "").strip().lower()
    if not SLUG_RE.match(v):
        raise ValueError("Slug may contain only lowercase letters, digits and hyphens")
    return v


def clean_phone(v: str) -> str:
    v = (v or "").strip()
    if not PHONE_RE.match(v) or not (7 <= len(re.sub(r"\D", "", v)) <= 15):
        raise ValueError("Enter a valid phone number (7–15 digits)")
    return v


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- public forms ----------
class LeadIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    phone: str
    company: str = Field(default="", max_length=160)
    message: str = Field(default="", max_length=4000)
    product_id: int | None = None
    preferred_date: date | None = None
    preferred_slot: str = Field(default="", max_length=40)
    source_page: str = Field(default="", max_length=200)
    website: str = ""  # honeypot – real users never fill this

    _phone = field_validator("phone")(clean_phone)

    @field_validator("name", "company", "message")
    @classmethod
    def strip(cls, v: str) -> str:
        return v.strip()


class DemoIn(LeadIn):
    product_id: int  # demo must be for a product

    @field_validator("preferred_date")
    @classmethod
    def future_date(cls, v: date | None) -> date | None:
        if v and v < date.today():
            raise ValueError("Preferred date cannot be in the past")
        return v


# ---------- auth ----------
class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=60)
    password: str = Field(min_length=1, max_length=200)


class PasswordChangeIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=10, max_length=200)


class UserOut(ORM):
    id: int
    username: str
    email: str
    full_name: str
    role: str
    is_active: bool
    last_login_at: datetime | None = None
    created_at: datetime | None = None


class UserIn(BaseModel):
    username: str = Field(min_length=3, max_length=60, pattern=r"^[A-Za-z0-9_.\-]+$")
    email: EmailStr
    full_name: str = Field(default="", max_length=120)
    role: Literal["admin", "editor"] = "editor"
    is_active: bool = True
    password: str | None = Field(default=None, min_length=10, max_length=200)


# ---------- content ----------
class ProductIn(BaseModel):
    slug: str = Field(min_length=2, max_length=120)
    name: str = Field(min_length=2, max_length=160)
    short_desc: str = Field(default="", max_length=300)
    description: str = ""
    features: str = ""
    industries: str = Field(default="", max_length=300)
    image: str = Field(default="", max_length=300)
    sort_order: int = 0
    is_active: bool = True

    _slug = field_validator("slug")(clean_slug)


class ProductOut(ProductIn, ORM):
    id: int


class ServiceIn(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    description: str = ""
    icon: str = Field(default="code", max_length=40)
    sort_order: int = 0
    is_active: bool = True


class ServiceOut(ServiceIn, ORM):
    id: int


class TestimonialIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    company: str = Field(default="", max_length=160)
    quote: str = Field(min_length=5, max_length=2000)
    rating: int = Field(default=5, ge=1, le=5)
    sort_order: int = 0
    is_active: bool = True


class TestimonialOut(TestimonialIn, ORM):
    id: int


class JobIn(BaseModel):
    slug: str = Field(min_length=2, max_length=140)
    title: str = Field(min_length=2, max_length=160)
    department: str = Field(default="Engineering", max_length=80)
    location: str = Field(default="Hubballi, Karnataka", max_length=120)
    employment_type: str = Field(default="Full-time", max_length=40)
    experience: str = Field(default="", max_length=60)
    skills: str = Field(default="", max_length=400)
    description: str = ""
    is_open: bool = True

    _slug = field_validator("slug")(clean_slug)


class JobOut(JobIn, ORM):
    id: int
    created_at: datetime | None = None


# ---------- admin: leads / applications ----------
class LeadOut(ORM):
    id: int
    kind: str
    name: str
    email: str
    phone: str
    company: str
    product_id: int | None
    product_name: str | None = None
    message: str
    preferred_date: date | None
    preferred_slot: str
    status: str
    notes: str
    source_page: str
    created_at: datetime


class LeadUpdate(BaseModel):
    status: Literal[LEAD_STATUSES] | None = None  # type: ignore[valid-type]
    notes: str | None = Field(default=None, max_length=8000)
    preferred_date: date | None = None
    preferred_slot: str | None = None


class ApplicationOut(ORM):
    id: int
    job_id: int | None
    job_title: str | None = None
    name: str
    email: str
    phone: str
    experience_years: str
    linkedin: str
    cover_note: str
    resume_name: str
    has_resume: bool = False
    status: str
    notes: str
    created_at: datetime


class ApplicationUpdate(BaseModel):
    status: Literal[APP_STATUSES] | None = None  # type: ignore[valid-type]
    notes: str | None = Field(default=None, max_length=8000)


class Page(BaseModel):
    items: list
    total: int
    page: int
    size: int
