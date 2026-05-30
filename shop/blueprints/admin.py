import csv
import io
import os
import time

from flask import Blueprint, current_app, flash, make_response, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from ..extensions import db
from ..models import Category, ContactMessage, Order, OrderItem, Product, ProductVariant, Review, ShippingRate, User
from ..uploads import save_product_image


bp = Blueprint("admin", __name__, url_prefix="/admin")


_LOCK_UNTIL = {}
_ATTEMPTS = {}


def _client_key():
    ip = request.headers.get("X-Forwarded-For", request.remote_addr) or "unknown"
    return ip.split(",")[0].strip()


def _is_locked(scope_key):
    until = _LOCK_UNTIL.get(scope_key)
    if not until:
        return False, 0
    now = time.time()
    if now >= until:
        _LOCK_UNTIL.pop(scope_key, None)
        return False, 0
    return True, int(until - now)


def _register_failure(scope_key):
    now = time.time()
    window_seconds = 10 * 60
    max_attempts = 6
    lock_seconds = 10 * 60

    lst = _ATTEMPTS.get(scope_key, [])
    lst = [t for t in lst if (now - t) <= window_seconds]
    lst.append(now)
    _ATTEMPTS[scope_key] = lst

    if len(lst) >= max_attempts:
        _LOCK_UNTIL[scope_key] = now + lock_seconds
        _ATTEMPTS[scope_key] = []


def _admin_user():
    admin_id = session.get("admin_id")
    if not admin_id:
        return None
    return User.query.get(int(admin_id))


def admin_logged_in():
    u = _admin_user()
    return bool(u and u.can_admin())


def require_admin():
    if not admin_logged_in():
        flash("ابتدا وارد پنل مدیریت شوید.", "error")
        return False
    return True


@bp.route("/", methods=["GET", "POST"])
def index():
    if not admin_logged_in():
        if request.method == "POST":
            username = (request.form.get("username") or "").strip()
            password = request.form.get("password") or ""
            scope_key = f"admin:{_client_key()}:{username.lower()}"
            locked, remaining = _is_locked(scope_key)
            if locked:
                flash(f"ورود موقتاً قفل است. {remaining} ثانیه دیگر تلاش کنید.", "error")
                return render_template("admin_login.html")

            user = User.query.filter_by(username=username).first()
            if not user or not user.can_admin() or not check_password_hash(user.password_hash, password):
                _register_failure(scope_key)
                flash("نام کاربری یا رمز عبور اشتباه است.", "error")
                return render_template("admin_login.html")

            session["admin_id"] = user.id
            flash("ورود مدیر انجام شد.", "success")
            return redirect(url_for("admin.index"))

        return render_template("admin_login.html")

    product_count = Product.query.count()
    order_count = Order.query.count()
    message_count = ContactMessage.query.count()
    user_count = User.query.count()

    latest_orders = Order.query.order_by(Order.created_at.desc()).limit(8).all()
    latest_messages = ContactMessage.query.order_by(ContactMessage.created_at.desc()).limit(8).all()

    return render_template(
        "admin_dashboard.html",
        stats={
            "product_count": product_count,
            "order_count": order_count,
            "message_count": message_count,
            "user_count": user_count,
        },
        latest_orders=latest_orders,
        latest_messages=latest_messages,
    )


@bp.route("/logout", methods=["POST"])
def logout():
    session.pop("admin_id", None)
    flash("خروج از پنل انجام شد.", "success")
    return redirect(url_for("admin.index"))


@bp.route("/products")
def products():
    if not require_admin():
        return redirect(url_for("admin.index"))
    q = (request.args.get("q") or "").strip()
    query = Product.query
    if q:
        query = query.filter(Product.name.ilike(f"%{q}%"))
    items = query.order_by(Product.created_at.desc()).all()
    return render_template("admin_products.html", products=items, q=q)


@bp.route("/product/new", methods=["GET", "POST"])
def product_new():
    if not require_admin():
        return redirect(url_for("admin.index"))

    categories = Category.query.order_by(Category.created_at.asc()).all()
    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        description = (request.form.get("description") or "").strip()
        category_id = (request.form.get("category_id") or "").strip()
        price_raw = (request.form.get("price") or "").strip()
        image_url = (request.form.get("image_url") or "").strip()
        uploaded = request.files.get("image_file")

        try:
            price = int(price_raw)
        except (TypeError, ValueError):
            price = None

        if not name or not description or not category_id or price is None or price < 0:
            flash("اطلاعات محصول کامل نیست.", "error")
            return render_template(
                "admin_product_form.html",
                mode="new",
                product={"name": name, "price": price_raw, "description": description, "category_id": category_id, "image_url": image_url},
                categories=categories,
                variants=[],
            )

        if not image_url:
            if uploaded and uploaded.filename:
                base_dir = os.path.dirname(current_app.static_folder)
                image_url, thumb_url, err = save_product_image(uploaded, base_dir=base_dir)
                if err:
                    flash(err, "error")
                    return render_template(
                        "admin_product_form.html",
                        mode="new",
                        product={"name": name, "price": price_raw, "description": description, "category_id": category_id, "image_url": image_url},
                        categories=categories,
                        variants=[],
                    )
            else:
                image_url = "https://picsum.photos/seed/product/900/600"
                thumb_url = None

        p = Product(
            name=name,
            price=price,
            description=description,
            category_id=int(category_id),
            image_url=image_url,
            is_active=True,
        )
        if "thumb_url" in locals():
            p.image_thumb_url = thumb_url
        db.session.add(p)
        db.session.flush()

        default_variant = ProductVariant(product_id=p.id, color="—", size="—", stock=10)
        db.session.add(default_variant)
        db.session.commit()
        flash("محصول اضافه شد.", "success")
        return redirect(url_for("admin.product_edit", product_id=p.id))

    return render_template(
        "admin_product_form.html",
        mode="new",
        product={"name": "", "price": "", "description": "", "category_id": (categories[0].id if categories else ""), "image_url": ""},
        categories=categories,
        variants=[],
    )


@bp.route("/product/<int:product_id>/edit", methods=["GET", "POST"])
def product_edit(product_id):
    if not require_admin():
        return redirect(url_for("admin.index"))

    product = Product.query.get_or_404(product_id)
    categories = Category.query.order_by(Category.created_at.asc()).all()
    variants = ProductVariant.query.filter_by(product_id=product.id).order_by(ProductVariant.created_at.asc()).all()

    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        description = (request.form.get("description") or "").strip()
        category_id = (request.form.get("category_id") or "").strip()
        price_raw = (request.form.get("price") or "").strip()
        image_url_form = (request.form.get("image_url") or "").strip()
        image_url = image_url_form or product.image_url
        is_active = bool(request.form.get("is_active"))
        uploaded = request.files.get("image_file")

        if image_url_form:
            product.image_thumb_url = None
        elif uploaded and uploaded.filename:
            base_dir = os.path.dirname(current_app.static_folder)
            new_url, thumb_url, err = save_product_image(uploaded, base_dir=base_dir)
            if err:
                flash(err, "error")
                return redirect(url_for("admin.product_edit", product_id=product.id))
            image_url = new_url
            product.image_thumb_url = thumb_url

        try:
            price = int(price_raw)
        except (TypeError, ValueError):
            price = None

        if not name or not description or not category_id or price is None or price < 0:
            flash("اطلاعات محصول کامل نیست.", "error")
            return render_template(
                "admin_product_form.html",
                mode="edit",
                product={"id": product.id, "name": name, "price": price_raw, "description": description, "category_id": category_id, "image_url": image_url, "is_active": is_active},
                categories=categories,
                variants=variants,
            )

        product.name = name
        product.description = description
        product.category_id = int(category_id)
        product.price = price
        product.image_url = image_url
        product.is_active = is_active
        db.session.commit()
        flash("محصول ویرایش شد.", "success")
        return redirect(url_for("admin.product_edit", product_id=product.id))

    return render_template(
        "admin_product_form.html",
        mode="edit",
        product={
            "id": product.id,
            "name": product.name,
            "price": product.price,
            "description": product.description,
            "category_id": product.category_id,
            "image_url": product.image_url,
            "is_active": product.is_active,
        },
        categories=categories,
        variants=variants,
    )


@bp.route("/product/<int:product_id>/delete", methods=["POST"])
def product_delete(product_id):
    if not require_admin():
        return redirect(url_for("admin.index"))
    product = Product.query.get_or_404(product_id)
    db.session.delete(product)
    db.session.commit()
    flash("محصول حذف شد.", "success")
    return redirect(url_for("admin.products"))


@bp.route("/product/<int:product_id>/variant/new", methods=["POST"])
def variant_new(product_id):
    if not require_admin():
        return redirect(url_for("admin.index"))
    product = Product.query.get_or_404(product_id)
    color = (request.form.get("color") or "").strip()
    size = (request.form.get("size") or "").strip()
    stock_raw = (request.form.get("stock") or "").strip()
    try:
        stock = int(stock_raw)
    except (TypeError, ValueError):
        stock = None

    if not color or not size or stock is None or stock < 0:
        flash("اطلاعات مدل (رنگ/سایز/موجودی) صحیح نیست.", "error")
        return redirect(url_for("admin.product_edit", product_id=product.id))

    v = ProductVariant(product_id=product.id, color=color, size=size, stock=stock)
    db.session.add(v)
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        flash("این ترکیب رنگ/سایز قبلاً ثبت شده است.", "error")
        return redirect(url_for("admin.product_edit", product_id=product.id))

    flash("مدل جدید اضافه شد.", "success")
    return redirect(url_for("admin.product_edit", product_id=product.id))


@bp.route("/variant/<int:variant_id>/update", methods=["POST"])
def variant_update(variant_id):
    if not require_admin():
        return redirect(url_for("admin.index"))
    v = ProductVariant.query.get_or_404(variant_id)
    stock_raw = (request.form.get("stock") or "").strip()
    try:
        stock = int(stock_raw)
    except (TypeError, ValueError):
        stock = None
    if stock is None or stock < 0:
        flash("موجودی معتبر نیست.", "error")
        return redirect(url_for("admin.product_edit", product_id=v.product_id))
    v.stock = stock
    db.session.commit()
    flash("موجودی بروزرسانی شد.", "success")
    return redirect(url_for("admin.product_edit", product_id=v.product_id))


@bp.route("/variant/<int:variant_id>/delete", methods=["POST"])
def variant_delete(variant_id):
    if not require_admin():
        return redirect(url_for("admin.index"))
    v = ProductVariant.query.get_or_404(variant_id)
    product_id = v.product_id
    db.session.delete(v)
    db.session.commit()
    flash("مدل حذف شد.", "success")
    return redirect(url_for("admin.product_edit", product_id=product_id))


@bp.route("/categories", methods=["GET", "POST"])
def categories():
    if not require_admin():
        return redirect(url_for("admin.index"))

    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        slug = (request.form.get("slug") or "").strip().lower()
        if not name or not slug:
            flash("نام و slug الزامی است.", "error")
            return redirect(url_for("admin.categories"))
        if Category.query.filter_by(slug=slug).first():
            flash("این slug قبلاً ثبت شده است.", "error")
            return redirect(url_for("admin.categories"))
        db.session.add(Category(name=name, slug=slug))
        db.session.commit()
        flash("دسته‌بندی اضافه شد.", "success")
        return redirect(url_for("admin.categories"))

    cats = Category.query.order_by(Category.created_at.asc()).all()
    return render_template("admin_categories.html", categories=cats)


@bp.route("/category/<int:category_id>/delete", methods=["POST"])
def category_delete(category_id):
    if not require_admin():
        return redirect(url_for("admin.index"))
    cat = Category.query.get_or_404(category_id)
    if cat.products:
        flash("برای حذف، ابتدا محصولات این دسته را منتقل کنید.", "error")
        return redirect(url_for("admin.categories"))
    db.session.delete(cat)
    db.session.commit()
    flash("دسته‌بندی حذف شد.", "success")
    return redirect(url_for("admin.categories"))


@bp.route("/orders")
def orders():
    if not require_admin():
        return redirect(url_for("admin.index"))
    q = (request.args.get("q") or "").strip()
    status = (request.args.get("status") or "").strip()
    query = Order.query
    if q:
        query = query.filter((Order.customer_name.ilike(f"%{q}%")) | (Order.tracking_code.ilike(f"%{q}%")))
    if status:
        query = query.filter(Order.status == status)
    items = query.order_by(Order.created_at.desc()).all()
    return render_template("admin_orders.html", orders=items, q=q, status=status, statuses=[""] + ["درحال پردازش", "ارسال‌شده", "تحویل‌شده"])


@bp.route("/order/<int:order_id>", methods=["GET", "POST"])
def order_detail(order_id):
    if not require_admin():
        return redirect(url_for("admin.index"))
    order = Order.query.get_or_404(order_id)
    if request.method == "POST":
        status = (request.form.get("status") or "").strip()
        tracking = (request.form.get("tracking_code") or "").strip()
        if status not in {"درحال پردازش", "ارسال‌شده", "تحویل‌شده"}:
            flash("وضعیت معتبر نیست.", "error")
            return redirect(url_for("admin.order_detail", order_id=order.id))
        order.status = status
        order.tracking_code = tracking or order.tracking_code
        db.session.commit()
        flash("سفارش بروزرسانی شد.", "success")
        return redirect(url_for("admin.order_detail", order_id=order.id))
    items = OrderItem.query.filter_by(order_id=order.id).all()
    return render_template("admin_order_detail.html", order=order, items=items, statuses=["درحال پردازش", "ارسال‌شده", "تحویل‌شده"])


@bp.route("/orders/export.csv")
def orders_export_csv():
    if not require_admin():
        return redirect(url_for("admin.index"))
    orders = Order.query.order_by(Order.created_at.desc()).all()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["id", "customer_name", "city", "phone", "shipping_method", "shipping_cost", "discount_code", "discount_amount", "total_price", "status", "tracking_code", "created_at"])
    for o in orders:
        writer.writerow([o.id, o.customer_name, o.city, o.phone, o.shipping_method, o.shipping_cost, o.discount_code or "", o.discount_amount, o.total_price, o.status, o.tracking_code or "", o.created_at.isoformat()])
    data = output.getvalue().encode("utf-8-sig")
    resp = make_response(data)
    resp.headers["Content-Type"] = "text/csv; charset=utf-8"
    resp.headers["Content-Disposition"] = "attachment; filename=orders.csv"
    return resp


@bp.route("/orders/export.xlsx")
def orders_export_xlsx():
    if not require_admin():
        return redirect(url_for("admin.index"))
    try:
        from openpyxl import Workbook
    except Exception:
        flash("کتابخانه Excel نصب نیست.", "error")
        return redirect(url_for("admin.orders"))

    orders = Order.query.order_by(Order.created_at.desc()).all()
    wb = Workbook()
    ws = wb.active
    ws.title = "Orders"
    ws.append(
        [
            "id",
            "customer_name",
            "city",
            "phone",
            "shipping_method",
            "shipping_cost",
            "discount_code",
            "discount_amount",
            "total_price",
            "status",
            "tracking_code",
            "created_at",
        ]
    )
    for o in orders:
        ws.append(
            [
                o.id,
                o.customer_name,
                o.city,
                o.phone,
                o.shipping_method,
                o.shipping_cost,
                o.discount_code or "",
                o.discount_amount,
                o.total_price,
                o.status,
                o.tracking_code or "",
                o.created_at.isoformat(),
            ]
        )
    buf = io.BytesIO()
    wb.save(buf)
    data = buf.getvalue()
    resp = make_response(data)
    resp.headers["Content-Type"] = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    resp.headers["Content-Disposition"] = "attachment; filename=orders.xlsx"
    return resp


@bp.route("/users")
def users():
    if not require_admin():
        return redirect(url_for("admin.index"))
    q = (request.args.get("q") or "").strip()
    role = (request.args.get("role") or "").strip()
    query = User.query
    if q:
        query = query.filter((User.username.ilike(f"%{q}%")) | (User.email.ilike(f"%{q}%")))
    if role:
        query = query.filter(User.role == role)
    items = query.order_by(User.created_at.desc()).all()
    return render_template("admin_users.html", users=items, q=q, role=role, roles=["", "customer", "staff", "admin"])


@bp.route("/user/<int:user_id>/update", methods=["POST"])
def user_update(user_id):
    if not require_admin():
        return redirect(url_for("admin.index"))
    u = User.query.get_or_404(user_id)
    role = (request.form.get("role") or "").strip()
    is_active = bool(request.form.get("is_active"))
    if role not in {"customer", "staff", "admin"}:
        flash("نقش معتبر نیست.", "error")
        return redirect(url_for("admin.users"))
    if u.username == "admin" and role != "admin":
        flash("نقش کاربر admin پیش‌فرض قابل تغییر نیست.", "error")
        return redirect(url_for("admin.users"))
    u.role = role
    u.is_active = is_active
    db.session.commit()
    flash("کاربر بروزرسانی شد.", "success")
    return redirect(url_for("admin.users"))


@bp.route("/reviews")
def reviews():
    if not require_admin():
        return redirect(url_for("admin.index"))
    items = Review.query.order_by(Review.created_at.desc()).limit(200).all()
    return render_template("admin_reviews.html", reviews=items)


@bp.route("/shipping", methods=["GET", "POST"])
def shipping():
    if not require_admin():
        return redirect(url_for("admin.index"))
    if request.method == "POST":
        city = (request.form.get("city") or "").strip()
        method = (request.form.get("method") or "").strip()
        cost_raw = (request.form.get("cost") or "").strip()
        eta_raw = (request.form.get("eta_days") or "").strip()
        try:
            cost = int(cost_raw)
            eta_days = int(eta_raw)
        except (TypeError, ValueError):
            cost = None
            eta_days = None
        if not city or method not in {"post", "courier"} or cost is None or cost < 0 or eta_days is None or eta_days < 0:
            flash("اطلاعات ارسال معتبر نیست.", "error")
            return redirect(url_for("admin.shipping"))
        existing = ShippingRate.query.filter_by(city=city, method=method).first()
        if existing:
            existing.cost = cost
            existing.eta_days = eta_days
        else:
            db.session.add(ShippingRate(city=city, method=method, cost=cost, eta_days=eta_days))
        db.session.commit()
        flash("نرخ ارسال ذخیره شد.", "success")
        return redirect(url_for("admin.shipping"))

    items = ShippingRate.query.order_by(ShippingRate.city.asc()).all()
    return render_template("admin_shipping.html", rates=items)
