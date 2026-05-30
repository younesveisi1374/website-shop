import os
import secrets

from PIL import Image
from werkzeug.utils import secure_filename


ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP", "GIF"}


def save_product_image(file_storage, base_dir, max_size=(2000, 2000), thumb_size=(560, 400)):
    if not file_storage or not getattr(file_storage, "filename", ""):
        return None, None, "فایلی انتخاب نشده است."

    if not (file_storage.mimetype or "").lower().startswith("image/"):
        return None, None, "فایل ارسالی عکس نیست."

    filename = secure_filename(file_storage.filename)
    if not filename:
        return None, None, "نام فایل معتبر نیست."

    upload_dir = os.path.join(base_dir, "static", "uploads")
    thumb_dir = os.path.join(upload_dir, "thumbs")
    os.makedirs(upload_dir, exist_ok=True)
    os.makedirs(thumb_dir, exist_ok=True)

    token = secrets.token_hex(10)
    base_name = f"p_{token}"

    try:
        img = Image.open(file_storage.stream)
        img.verify()
        file_storage.stream.seek(0)
        img = Image.open(file_storage.stream)
        fmt = (img.format or "").upper()
        img = img.convert("RGB")
    except Exception:
        return None, None, "عکس معتبر نیست یا قابل پردازش نیست."

    if fmt and fmt not in ALLOWED_FORMATS:
        return None, None, "فرمت عکس پشتیبانی نمی‌شود."

    img_copy = img.copy()
    img_copy.thumbnail(max_size)

    original_path = os.path.join(upload_dir, f"{base_name}.jpg")
    thumb_path = os.path.join(thumb_dir, f"{base_name}_thumb.jpg")

    try:
        img_copy.save(original_path, format="JPEG", quality=88, optimize=True)
        thumb = img.copy()
        thumb.thumbnail(thumb_size)
        thumb = thumb.convert("RGB")
        thumb.save(thumb_path, format="JPEG", quality=82, optimize=True)
    except Exception:
        return None, None, "ذخیره‌سازی عکس با خطا مواجه شد."

    return f"/static/uploads/{base_name}.jpg", f"/static/uploads/thumbs/{base_name}_thumb.jpg", None
