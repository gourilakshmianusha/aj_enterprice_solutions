"""One-time import of data from the old Java/MySQL database (ajes1) into the new PostgreSQL database.

What it copies
  contact  -> leads (kind=contact)
  demo     -> leads (kind=demo)
  career   -> applications (+ copies resume files if --resume-dir is given)

What it deliberately does NOT copy
  user / role / login – the old passwords were stored in plain text. Create fresh
  accounts in Admin -> Users instead, and treat the old passwords as exposed.

Usage (run from the backend folder, with the new .env in place):
  pip install pymysql
  python ../deploy/migrate_from_mysql.py --mysql "mysql://user:user@localhost:3306/ajes1" \
         --resume-dir "D:/"            # folder where the old app saved resumes (optional)
  Add --dry-run to only print counts.
"""
import argparse
import shutil
import sys
import uuid
from pathlib import Path
from urllib.parse import unquote, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

import pymysql  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.models import Application, Lead  # noqa: E402
from app.seed import init_db  # noqa: E402


def mysql_conn(url: str):
    u = urlparse(url)
    return pymysql.connect(host=u.hostname or "localhost", port=u.port or 3306, user=unquote(u.username or ""),
                           password=unquote(u.password or ""), database=u.path.lstrip("/"),
                           cursorclass=pymysql.cursors.DictCursor, charset="utf8mb4")


def rows(cur, table):
    try:
        cur.execute(f"SELECT * FROM `{table}`")
        return cur.fetchall()
    except pymysql.err.ProgrammingError:
        print(f"  (table {table} not found – skipped)")
        return []


def clip(v, n):
    return (str(v or "").strip())[:n]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mysql", required=True)
    ap.add_argument("--resume-dir", default="")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    init_db()
    src = mysql_conn(a.mysql)
    cur = src.cursor()
    contacts, demos, careers = rows(cur, "contact"), rows(cur, "demo"), rows(cur, "career")
    print(f"Found: {len(contacts)} contacts, {len(demos)} demo requests, {len(careers)} career applications")
    if a.dry_run:
        return

    resume_dst = get_settings().upload_dir / "resumes"
    resume_dst.mkdir(parents=True, exist_ok=True)
    added = {"leads": 0, "applications": 0, "resumes": 0, "skipped": 0}
    with SessionLocal() as db:
        existing = {(l.kind, l.email, l.message) for l in db.scalars(select(Lead))}
        for kind, data in (("contact", contacts), ("demo", demos)):
            for r in data:
                key = (kind, clip(r.get("email"), 160), clip(r.get("description"), 4000))
                if key in existing:
                    added["skipped"] += 1
                    continue
                db.add(Lead(kind=kind, name=clip(r.get("name"), 120) or "(no name)", email=key[1],
                            phone=clip(r.get("phone_number"), 20), message=key[2],
                            status="closed", notes="Imported from old website", source_page="legacy"))
                added["leads"] += 1

        existing_apps = {(x.email, x.name) for x in db.scalars(select(Application))}
        for r in careers:
            if (clip(r.get("email"), 160), clip(r.get("name"), 120) or "(no name)") in existing_apps:
                added["skipped"] += 1
                continue
            rel, original = "", clip(r.get("attach_file"), 200)
            if a.resume_dir and original:
                src_file = Path(a.resume_dir) / Path(original).name
                if src_file.is_file() and src_file.suffix.lower() in (".pdf", ".doc", ".docx"):
                    name = f"{uuid.uuid4().hex}{src_file.suffix.lower()}"
                    shutil.copy2(src_file, resume_dst / name)
                    rel = f"resumes/{name}"
                    added["resumes"] += 1
            db.add(Application(name=clip(r.get("name"), 120) or "(no name)", email=clip(r.get("email"), 160),
                               phone=clip(r.get("phone_number"), 20), resume_path=rel,
                               resume_name=original if rel else "", status="new",
                               notes="Imported from old website"))
            added["applications"] += 1
        db.commit()
    print("Imported:", added)


if __name__ == "__main__":
    main()
