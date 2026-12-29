"""Safe file handling.

Old code wrote uploads to D:\\ and served /downloadImage/{fileName} straight from disk
(path traversal: ../../ could read any file). Now:
  * resumes get a random name, live outside the web root, and are only
    downloadable by signed-in staff;
  * file type is checked by magic bytes, not just the extension;
  * product images are re-encoded by Pillow (strips scripts/metadata).
"""
import io
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile
from PIL import Image

from .config import get_settings

RESUME_TYPES = {
    ".pdf": (b"%PDF",),
    ".doc": (b"\xd0\xcf\x11\xe0",),
    ".docx": (b"PK\x03\x04",),
}


def _dir(sub: str) -> Path:
    d = get_settings().upload_dir / sub
    d.mkdir(parents=True, exist_ok=True)
    return d


async def _read_limited(f: UploadFile, max_mb: int) -> bytes:
    limit = max_mb * 1024 * 1024
    data = await f.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"File too large (max {max_mb} MB)")
    if not data:
        raise HTTPException(400, "Empty file")
    return data


async def save_resume(f: UploadFile) -> tuple[str, str]:
    """Returns (stored_relative_path, original_filename)."""
    original = Path(f.filename or "resume").name[:150]
    ext = Path(original).suffix.lower()
    if ext not in RESUME_TYPES:
        raise HTTPException(400, "Resume must be a PDF, DOC or DOCX file")
    data = await _read_limited(f, get_settings().max_resume_mb)
    if not data.startswith(RESUME_TYPES[ext]):
        raise HTTPException(400, "File content does not match its extension")
    name = f"{uuid.uuid4().hex}{ext}"
    (_dir("resumes") / name).write_bytes(data)
    return f"resumes/{name}", original


def resume_abspath(rel: str) -> Path | None:
    if not rel:
        return None
    base = (get_settings().upload_dir / "resumes").resolve()
    p = (get_settings().upload_dir / rel).resolve()
    if base not in p.parents or not p.is_file():
        return None
    return p


async def save_image(f: UploadFile) -> str:
    """Re-encodes to WebP (max 1600px). Returns public URL path /media/products/<name>."""
    data = await _read_limited(f, get_settings().max_image_mb)
    try:
        im = Image.open(io.BytesIO(data))
        im.verify()
        im = Image.open(io.BytesIO(data))
    except Exception:
        raise HTTPException(400, "Not a valid image")
    if im.width * im.height > 60_000_000:
        raise HTTPException(400, "Image dimensions too large")
    im = im.convert("RGBA" if im.mode in ("RGBA", "LA", "P") else "RGB")
    im.thumbnail((1600, 1600))
    name = f"{uuid.uuid4().hex}.webp"
    im.save(_dir("products") / name, "WEBP", quality=82, method=5)
    return f"/media/products/{name}"


def delete_resume(rel: str) -> None:
    p = resume_abspath(rel)
    if p:
        p.unlink(missing_ok=True)
