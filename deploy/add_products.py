"""Add products from the built-in list to an EXISTING database (skips any that already exist).

New installs get every product automatically; use this on a database created before a product was added.

Run from the backend folder, with the venv active:
  Windows:  python ..\\deploy\\add_products.py
  Ubuntu:   sudo -u ajes /opt/ajes-website/venv/bin/python /opt/ajes-website/deploy/add_products.py
Optional: pass slugs to add only those, e.g.  python ../deploy/add_products.py estateflow
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from sqlalchemy import func, select  # noqa: E402

from app.db import SessionLocal  # noqa: E402
from app.models import Product, SiteSetting  # noqa: E402
from app.seed import PRODUCTS, init_db  # noqa: E402

DEFAULT_SLUGS = ["logistics-inventory-management", "estateflow"]


def main() -> None:
    wanted = sys.argv[1:] or DEFAULT_SLUGS
    init_db()
    with SessionLocal() as db:
        existing = set(db.scalars(select(Product.slug)))
        next_order = (db.scalar(select(func.max(Product.sort_order))) or 0) + 1
        added = []
        for name, slug, img, short, desc, feats, ind in PRODUCTS:
            if slug not in wanted:
                continue
            if slug in existing:
                print(f"  already exists: {name}")
                continue
            db.add(Product(name=name, slug=slug, image=f"/assets/img/products/{img}", short_desc=short,
                           description=desc, features=feats, industries=ind, sort_order=next_order))
            next_order += 1
            added.append(name)
        if added:
            stat = db.get(SiteSetting, "stat_products")
            count = db.scalar(select(func.count()).select_from(Product).where(Product.is_active)) + len(added)
            if stat and stat.value.isdigit():
                stat.value = str(count)  # keep the home-page "Ready products" number in step
        db.commit()
    print("Added:", ", ".join(added) if added else "nothing new")


if __name__ == "__main__":
    main()
