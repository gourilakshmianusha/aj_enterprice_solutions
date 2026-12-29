# AJ Enterprise Solutions: Website v2

This rebuilds the AJES company website. The old stack was **Spring Boot + MySQL + Angular**. The new one is:

| Layer | Old | New |
|---|---|---|
| Backend | Java 11, Spring Boot 2.7, JPA, port 5050 | **Python 3.11+, FastAPI, SQLAlchemy 2** |
| Database | MySQL (`ajes1`) | **PostgreSQL 14+** |
| Frontend | Angular 15 + Material + Bootstrap (npm build, 2.7 MB of JS) | **Plain HTML + CSS + vanilla JS** (no build step, 64 KB of JS incl. admin) |
| Images | 25 MB of JPG/PNG | 0.56 MB WebP (same pictures) |
| Deployment | `java -jar` + `ng build` | One Python service behind nginx (or `docker compose up`) |

The site keeps the existing content, logo, colours, products, mission/vision and contact details. The new features are listed below.

---

## 1. What I found in the old code (security, please read)

These problems are in the old code. The old site is still live, so treat them as urgent:

1. **Passwords were stored in plain text.** `NoOpPasswordEncoder` was used. Anyone with DB access could read every admin password. *Treat all old admin passwords as compromised and change them anywhere they were reused.*
2. **The JWT secret was hard-coded as `"ajes"`.** Anyone could forge an admin token.
3. **Anonymous users could list, edit and delete users.** `/ajes/user/**` was `permitAll()`.
4. **Enquiries, demo requests and applicants were public.** `GET /ajes/contact/`, `/ajes/demo/`, `/ajes/careers/` and `/ajes/downloadImage2/{id}` were all `permitAll()`, so anyone could download every customer's details and every candidate's resume.
5. **Path traversal.** `/ajes/downloadImage/{fileName}` read `new File("D:\\", fileName)`. A request like `..\..\Windows\win.ini` could read any file on the server.
6. **The JWT filter never actually authenticated anyone.** It validated the token but never put it into the `SecurityContext`.
7. **There was no upload validation.** Any file type and any content was accepted.
8. **Admin pages relied only on Angular route guards**, which are client-side, while the APIs underneath were open.

All of these are fixed in v2 (see §4).

---

## 2. Features

**Kept from the old site:** Home, About (mission, vision, why choose us), Services, Products (the same 9), Careers with resume upload, Contact, Book a Demo, admin login, the enquiries table and the resumes table.

**New on the public site**
- **Products are managed from the admin panel** (they were hard-coded before). Each product has its own detail page with features, industries and an inline demo booking form.
- Product search and industry filter chips.
- **Job openings** are managed from admin. Candidates apply to a specific role or send a general application, with drag-and-drop resume upload (PDF/DOC/DOCX, max 5 MB).
- **Demo booking** captures the product, a preferred date and a time slot.
- Testimonials section (hidden until you add one), a stats strip and a "how we work" process section.
- A WhatsApp click-to-chat button, Google Map on the contact page, and a Privacy Policy page with a consent checkbox on every form (for India's DPDP Act, 2023).
- SEO: per-page titles and descriptions, Open Graph tags, an automatic `sitemap.xml` and `robots.txt`.
- Spam protection: a honeypot field, per-IP rate limits and validation on both client and server.
- Responsive layout, keyboard accessible, and respects reduced-motion settings.

**New admin panel (`/admin/`)**
- **Dashboard:** new enquiries, new demos, scheduled demos, new applications, a 30-day leads chart, most-requested products, and recent activity.
- **Enquiries and demo requests:** search, filter by status and date, a detail drawer with one-click Email, Call and WhatsApp, status tracking (new, contacted, scheduled, won, closed), internal notes, rescheduling of demo dates, and **CSV export**.
- **Applications:** filter by job and status, a hiring pipeline (new, shortlisted, interview, offered, hired, rejected), interview notes, secure resume download, and CSV export.
- **Content management:** products (with image upload, auto-converted to WebP), services, testimonials, job openings and site settings (address, phone, hero text, stats, social links).
- **Users and roles:** *admin* has full access. *Editor* can manage leads, applications and content, but cannot manage users or settings, or delete leads or applications.
- **Audit log:** who did what and when, from which IP. This includes every resume download.
- **E-mail notifications:** the team gets an email for each new lead or application, and the sender gets an automatic acknowledgement. This is optional and needs SMTP settings.
- Password change, plus account lockout after 5 failed logins.

---

## 3. Project layout

```
ajes-website/
├── backend/
│   ├── requirements.txt
│   └── app/
│       ├── main.py          # app, security headers, sitemap, static mounts
│       ├── config.py        # settings from .env
│       ├── db.py  models.py  schemas.py
│       ├── security.py      # bcrypt, JWT cookie session, CSRF, roles, audit
│       ├── ratelimit.py  uploads.py  mailer.py
│       ├── seed.py          # creates tables + seeds old site content + first admin
│       └── routers/  public.py  auth.py  admin.py
├── frontend/                # served as-is by nginx
│   ├── index.html about.html services.html products.html product.html
│   ├── careers.html contact.html demo.html privacy.html 404.html
│   ├── assets/css/site.css  assets/js/site.js  assets/img/
│   └── admin/  index.html admin.js admin.css
├── deploy/  nginx.conf  ajes-website.service  backup.sh  migrate_from_mysql.py
├── Dockerfile  docker-compose.yml  .env.example
```

**Old table to new table mapping**

| Old (MySQL) | New (PostgreSQL) |
|---|---|
| `user`, `role`, `user_role` | `users` (single `role` column: `admin`/`editor`, bcrypt hash) |
| `login` | dropped (an unused duplicate of `user`) |
| `contact`, `demo` | `leads` (`kind` = `contact`/`demo`, plus status, notes, product, preferred date) |
| `career` | `applications`, plus a new `jobs` table |
| `image_table` | dropped (resumes are tracked on `applications`) |
| new | `products`, `services`, `testimonials`, `settings`, `audit_log` |

---

## 4. Security design (v2)

- Passwords are hashed with **bcrypt** (12 rounds). Login takes the same time whether or not the username exists.
- The session is an **HttpOnly, Secure, SameSite=Strict cookie** holding a JWT signed with a random `SECRET_KEY` from `.env`. The app refuses to start in production with a weak key.
- **CSRF:** every state-changing admin request must carry a `X-CSRF-Token` header that matches a second cookie (double-submit).
- Changing a password, changing a role or deactivating a user signs that user out everywhere (`token_version`).
- **Every `/api/admin/*` route requires a valid session on the server.** Deleting and managing users or settings require the admin role.
- Uploads are checked by **magic bytes**, size-capped, stored under random names **outside the web root**, and downloaded only through an authenticated endpoint. Product images are re-encoded by Pillow, which strips anything embedded.
- **CSV exports are protected against formula injection.** Values starting with `=`, `@` or `+cmd` are neutralised. Phone numbers are left untouched.
- Rate limits apply in nginx (`limit_req`) and in the app: 5 forms per 10 minutes and 10 logins per 15 minutes per IP. Accounts lock for 15 minutes after 5 failures.
- Strict **Content-Security-Policy** (no inline scripts), HSTS, nosniff, frame protection, and `Cache-Control: no-store` on API responses.
- Everything inserted from the API is HTML-escaped in the frontend, which prevents stored XSS from form submissions.
- Swagger docs (`/api/docs`) are switched off in production.

---

## 5. Run locally on Windows (PowerShell)

Locally the app uses **SQLite** by default, so you only need **Python 3.11+**. There's nothing else to install. The database is a single file, `ajes.db`, in the project folder.

```powershell
cd ajes-website
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r backend\requirements.txt
@"
ENVIRONMENT=development
SECRET_KEY=dev-only-secret-key-change-me-in-production-123456
COOKIE_SECURE=false
SERVE_FRONTEND=true
ADMIN_PASSWORD=Admin@12345
"@ | Set-Content -Encoding ascii .env
cd backend
python -m uvicorn app.main:app --reload --port 8000
```

Open http://localhost:8000 for the site and http://localhost:8000/admin/ for the admin panel (`admin` / `Admin@12345`).

- `python -m pip` and `python -m uvicorn` avoid Windows Application Control blocking `pip.exe` and `uvicorn.exe`.
- To reset everything, stop the server and delete `ajes.db*`.
- To use PostgreSQL instead, add `DATABASE_URL=postgresql+psycopg://ajes:PASSWORD@localhost:5432/ajes` to `.env`.

**SQLite or PostgreSQL?** SQLite handles a company website with modest traffic easily, and backup is just copying the file. Use PostgreSQL on the live server once you expect many simultaneous writes or several app servers. On Ubuntu, PostgreSQL is a single `apt install` (section 6). The Docker setup and `backup.sh` assume PostgreSQL.

---

## 6. Deploy on Ubuntu / Debian (production)

**Quick way:** upload the project to `/opt/ajes-website` and run:

```bash
sudo bash /opt/ajes-website/deploy/setup_server.sh aajes.com you@example.com
```

The script installs everything, creates the database, generates secrets and the admin password, starts the service, and sets up HTTPS once DNS points to the server. It is safe to re-run.

**Manual steps** (what the script does):

```bash
# as root
apt update && apt install -y python3-venv python3-pip postgresql nginx certbot python3-certbot-nginx
useradd -r -m -d /opt/ajes-website -s /usr/sbin/nologin ajes
mkdir -p /var/lib/ajes-website/uploads && chown -R ajes:ajes /var/lib/ajes-website

# database
sudo -u postgres psql -c "CREATE USER ajes WITH PASSWORD 'STRONG_DB_PASSWORD';" -c "CREATE DATABASE ajes OWNER ajes;"

# code
cp -r ajes-website/* /opt/ajes-website/ && cd /opt/ajes-website
python3 -m venv venv && venv/bin/pip install -r backend/requirements.txt
cp .env.example .env && nano .env      # set SECRET_KEY, DATABASE_URL, ADMIN_PASSWORD, SMTP_*, COOKIE_SECURE=true
python3 -c "import secrets; print(secrets.token_urlsafe(48))"   # paste as SECRET_KEY
chown -R ajes:ajes /opt/ajes-website && chmod 600 .env

# service
cp deploy/ajes-website.service /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now ajes-website
journalctl -u ajes-website -n 30      # shows the generated admin password if ADMIN_PASSWORD was empty

# nginx + HTTPS
certbot certonly --nginx -d aajes.com -d www.aajes.com
cp deploy/nginx.conf /etc/nginx/sites-available/ajes-website
ln -s /etc/nginx/sites-available/ajes-website /etc/nginx/sites-enabled/
nginx -t && systemctl reload nginx

# nightly backups
crontab -e   # add: 15 2 * * * /opt/ajes-website/deploy/backup.sh >> /var/log/ajes-backup.log 2>&1
```

Change `aajes.com` in `deploy/nginx.conf` and `SITE_URL` to your real domain.

**Docker alternative:** `cp .env.example .env`, set `SECRET_KEY`, `DB_PASSWORD` and `ADMIN_PASSWORD`, then run `docker compose up -d --build`. The site is served on `127.0.0.1:8080`. Put nginx or Caddy with HTTPS in front of it.

---

## Deploy on Vercel

The project root contains a Vercel entry point in `pyproject.toml`. In the Vercel project settings, set the Root Directory to the repository root and add these environment variables:

- `ENVIRONMENT=production`
- `SECRET_KEY` set to a random value of at least 32 characters
- `SITE_URL=https://aj-enterprice-solutions.vercel.app`
- `COOKIE_SECURE=true`
- `DATABASE_URL` set to a persistent PostgreSQL connection string for production data
- `ADMIN_PASSWORD` set to a strong initial admin password

Vercel's filesystem is temporary. If `DATABASE_URL` is missing, the app uses SQLite under `/tmp` so it can start, but submitted forms and admin changes will disappear when the function instance is recycled. Use PostgreSQL for persistent data. Uploads also need persistent object storage for production because Vercel's `/tmp` upload directory is temporary.

After saving the settings, redeploy the project from Vercel so the new entry point and environment variables are applied.

---

## 7. Importing data from the old MySQL database

```bash
cd /opt/ajes-website/backend
../venv/bin/pip install pymysql
../venv/bin/python ../deploy/migrate_from_mysql.py --mysql "mysql://user:user@OLD_HOST:3306/ajes1" --dry-run
../venv/bin/python ../deploy/migrate_from_mysql.py --mysql "mysql://user:user@OLD_HOST:3306/ajes1" --resume-dir /path/to/old/D_drive_copy
```

This imports old contacts and demos as leads (status *closed*, note "Imported from old website"), and old careers as applications, copying any resume files it finds. It is safe to run more than once because it skips records already imported. **Old users are not imported** because their passwords were plain text. Create fresh accounts in **Admin → Users**.

---

## 8. Day-to-day

- **Add a product:** Admin → Products → *Add product*. Fill in the name (the slug auto-fills), upload an image, and list features one per line. The product appears on the website immediately.
- **Post a job:** Admin → Job openings → *Add job*. Untick "Accepting applications" to close it. Existing applicants are kept.
- **Change the phone number, address or hero text:** Admin → Site settings.
- **Promote someone to editor:** Admin → Users → *Add user*, role *editor*.

## 9. API summary

| Method | Path | Auth |
|---|---|---|
| GET | `/api/public/site`, `/api/public/products`, `/api/public/products/{slug}`, `/api/public/jobs` | public |
| POST | `/api/public/contact`, `/api/public/demo` (JSON), `/api/public/apply` (multipart) | public, rate-limited |
| POST | `/api/auth/login`, `/api/auth/logout`, `/api/auth/change-password`; GET `/api/auth/me` | — / session |
| GET/PATCH/DELETE | `/api/admin/leads[...]`, `/api/admin/applications[...]` (+ `/export.csv`, `/{id}/resume`) | session (delete = admin) |
| CRUD | `/api/admin/products`, `services`, `testimonials`, `jobs`; POST `/api/admin/upload-image` | session |
| GET/PUT | `/api/admin/settings` | session (PUT = admin) |
| CRUD / GET | `/api/admin/users`, `/api/admin/audit` | admin |
| GET | `/api/health`, `/sitemap.xml`, `/robots.txt` | public |

## 10. Tradeoffs and suggested next phases

- **No Alembic migrations yet.** Tables are created with `create_all` on startup. That is fine for a first deploy. Add Alembic (Phase 2) before you change any existing column.
- **Rate-limit counters are per worker process.** With 2 workers the app-level limit is effectively doubled. nginx `limit_req` is the real guard. Move to Redis only if you scale out.
- **Pages are rendered with JavaScript.** Google renders JS, and titles and meta tags are in the static HTML, but product detail pages get their final title from JS. If SEO becomes a priority, render `product.html` server-side with Jinja2 (Phase 3).
- **Google Fonts are loaded from Google.** Self-host the font files if you want zero third-party requests.

Suggested phases:

1. **Phase 1 (this delivery):** go live, import old data, and add real testimonials and client logos.
2. **Phase 2:** Alembic migrations, a blog/news section for SEO, and a newsletter sign-up.
3. **Phase 3:** server-side rendered product pages, multi-language (Kannada/Hindi), and Google Calendar invites for scheduled demos.
