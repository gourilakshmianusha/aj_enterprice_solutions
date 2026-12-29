import logging
from contextlib import asynccontextmanager
from datetime import date
from xml.sax.saxutils import escape

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .config import BASE_DIR, get_settings
from .db import get_db
from .models import Job, Product
from .routers import admin, auth, public
from .seed import init_db

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="AJES Website API", version="2.0.0", lifespan=lifespan,
              docs_url=None if settings.is_production else "/api/docs",
              redoc_url=None, openapi_url=None if settings.is_production else "/api/openapi.json")

if settings.cors_origins:
    app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in settings.cors_origins.split(",")],
                       allow_credentials=True, allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp: Response = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    resp.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    resp.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src 'self' https://fonts.gstatic.com; script-src 'self'; "
        "frame-src https://www.google.com https://maps.google.com; connect-src 'self'; "
        "base-uri 'self'; form-action 'self'; frame-ancestors 'self'")
    if request.url.path.startswith("/api/"):
        resp.headers.setdefault("Cache-Control", "no-store")
    if settings.cookie_secure:
        resp.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return resp


@app.exception_handler(RequestValidationError)
async def validation_handler(_: Request, exc: RequestValidationError):
    """Return the first readable error message, so the plain-JS forms can show it directly."""
    errs = exc.errors()
    fields = {}
    for e in errs:
        loc = [str(x) for x in e.get("loc", []) if x not in ("body", "query", "path")]
        fields[".".join(loc) or "form"] = e.get("msg", "Invalid value").replace("Value error, ", "")
    first = next(iter(fields.items()), ("form", "Invalid input"))
    return JSONResponse(status_code=422, content={"detail": f"{first[0]}: {first[1]}", "fields": fields})


app.include_router(public.router)
app.include_router(auth.router)
app.include_router(admin.router)


@app.get("/api/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok"}


@app.get("/robots.txt", include_in_schema=False)
def robots():
    return PlainTextResponse(f"User-agent: *\nDisallow: /admin/\nDisallow: /api/\n"
                             f"Sitemap: {settings.site_url}/sitemap.xml\n")


@app.get("/sitemap.xml", include_in_schema=False)
def sitemap(db: Session = Depends(get_db)):
    base = settings.site_url.rstrip("/")
    pages = ["/", "/about.html", "/services.html", "/products.html", "/careers.html", "/contact.html",
             "/demo.html"]
    pages += [f"/product.html?slug={p}" for p in db.scalars(select(Product.slug).where(Product.is_active))]
    today = date.today().isoformat()
    urls = "".join(f"<url><loc>{escape(base + p)}</loc><lastmod>{today}</lastmod></url>" for p in pages)
    return Response(f'<?xml version="1.0" encoding="UTF-8"?>'
                    f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>',
                    media_type="application/xml")


# Public product images uploaded from the admin panel
(settings.upload_dir / "products").mkdir(parents=True, exist_ok=True)
app.mount("/media/products", StaticFiles(directory=settings.upload_dir / "products"), name="media")

# Frontend (in production nginx serves this folder directly; this is a convenience for dev / single-box)
if settings.serve_frontend:
    app.mount("/", StaticFiles(directory=BASE_DIR / "frontend", html=True), name="frontend")
