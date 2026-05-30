import secrets

from flask import Blueprint, flash, jsonify, redirect, render_template, request, session, url_for

from ..extensions import db
from ..models import Coupon, Order, OrderItem, ProductVariant, ShippingRate
from .auth import current_user, login_required


bp = Blueprint("cart", __name__)


ORDER_STATUSES = ["درحال پردازش", "ارسال‌شده", "تحویل‌شده"]


def format_toman(value):
    try:
        value_int = int(value)
    except (TypeError, ValueError):
        return "—"
    return f"{value_int:,} تومان"


def _cart_state():
    state = session.get("cart_state")
    if not isinstance(state, dict):
        state = {}
    items = state.get("items")
    if not isinstance(items, dict):
        items = {}
    normalized_items = {}
    for k, v in items.items():
        try:
            variant_id = int(k)
            qty = int(v)
        except (TypeError, ValueError):
            continue
        if qty <= 0:
            continue
        normalized_items[str(variant_id)] = qty
    state["items"] = normalized_items

    coupon_code = (state.get("coupon_code") or "").strip().upper()
    state["coupon_code"] = coupon_code

    city = (state.get("city") or "").strip()
    method = (state.get("shipping_method") or "").strip()
    state["city"] = city
    state["shipping_method"] = method

    session["cart_state"] = state
    return state


def cart_count():
    if not session.get("user_id"):
        return 0
    st = _cart_state()
    return sum(st["items"].values())


def _load_items():
    st = _cart_state()
    variant_ids = [int(i) for i in st["items"].keys()]
    if not variant_ids:
        return []
    variants = ProductVariant.query.filter(ProductVariant.id.in_(variant_ids)).all()
    vmap = {v.id: v for v in variants}

    items = []
    for vid_str, qty in st["items"].items():
        vid = int(vid_str)
        v = vmap.get(vid)
        if not v:
            continue
        p = v.product
        unit_price = v.effective_price()
        items.append(
            {
                "variant": v,
                "product": p,
                "quantity": qty,
                "unit_price": unit_price,
                "line_total": unit_price * qty,
                "in_stock": v.stock,
            }
        )
    return items


def _calc_shipping(city, method):
    if not city or method not in {"post", "courier"}:
        return 0, None
    rate = ShippingRate.query.filter_by(city=city, method=method).first()
    if not rate:
        return 0, None
    return int(rate.cost), int(rate.eta_days)


def _calc_discount(subtotal, code):
    if not code:
        return 0, None
    coupon = Coupon.query.filter_by(code=code).first()
    if not coupon or not coupon.is_valid_now():
        return 0, None
    return int(coupon.calc_discount(subtotal)), coupon


def cart_totals():
    items = _load_items()
    subtotal = sum(i["line_total"] for i in items)
    st = _cart_state()
    discount, coupon = _calc_discount(subtotal, st.get("coupon_code"))
    city = st.get("city") or ""
    method = st.get("shipping_method") or ""
    shipping_cost, eta_days = _calc_shipping(city, method)
    total = max(0, subtotal - discount) + shipping_cost
    return {
        "items": items,
        "subtotal": subtotal,
        "discount": discount,
        "coupon": coupon,
        "shipping_cost": shipping_cost,
        "eta_days": eta_days,
        "city": city,
        "shipping_method": method,
        "total": total,
    }


@bp.route("/cart", methods=["GET", "POST"])
def cart():
    if request.method == "POST" and request.is_json:
        guard = login_required()
        if guard is not None:
            return jsonify({"ok": False, "message": "برای استفاده از سبد خرید ابتدا وارد شوید."}), 401

        data = request.get_json(silent=True) or {}
        action = (data.get("action") or "").strip().lower()
        st = _cart_state()

        if action == "add":
            try:
                variant_id = int(data.get("variant_id"))
                quantity = int(data.get("quantity", 1))
            except (TypeError, ValueError):
                return jsonify({"ok": False, "message": "درخواست نامعتبر است."}), 400
            if quantity <= 0:
                quantity = 1
            v = ProductVariant.query.get(variant_id)
            if not v or not v.product.is_active:
                return jsonify({"ok": False, "message": "محصول/مدل پیدا نشد."}), 404
            current_qty = int(st["items"].get(str(variant_id), 0))
            next_qty = current_qty + quantity
            if next_qty > v.stock:
                return jsonify({"ok": False, "message": "موجودی کافی نیست."}), 400
            st["items"][str(variant_id)] = next_qty
            session["cart_state"] = st
            totals = cart_totals()
            return jsonify({"ok": True, "message": "به سبد خرید اضافه شد.", "cart_count": cart_count(), "total": totals["total"]})

        if action == "update":
            try:
                variant_id = int(data.get("variant_id"))
                quantity = int(data.get("quantity"))
            except (TypeError, ValueError):
                return jsonify({"ok": False, "message": "درخواست نامعتبر است."}), 400
            v = ProductVariant.query.get(variant_id)
            if v and quantity > v.stock:
                return jsonify({"ok": False, "message": "موجودی کافی نیست."}), 400
            if quantity <= 0:
                st["items"].pop(str(variant_id), None)
            else:
                st["items"][str(variant_id)] = quantity
            session["cart_state"] = st
            totals = cart_totals()
            return jsonify(
                {
                    "ok": True,
                    "cart_count": cart_count(),
                    "subtotal_text": format_toman(totals["subtotal"]),
                    "discount_text": format_toman(totals["discount"]),
                    "shipping_text": format_toman(totals["shipping_cost"]),
                    "total_text": format_toman(totals["total"]),
                }
            )

        if action == "remove":
            try:
                variant_id = int(data.get("variant_id"))
            except (TypeError, ValueError):
                return jsonify({"ok": False, "message": "درخواست نامعتبر است."}), 400
            st["items"].pop(str(variant_id), None)
            session["cart_state"] = st
            totals = cart_totals()
            return jsonify(
                {
                    "ok": True,
                    "cart_count": cart_count(),
                    "total_text": format_toman(totals["total"]),
                }
            )

        if action == "apply_coupon":
            code = (data.get("code") or "").strip().upper()
            st["coupon_code"] = code
            session["cart_state"] = st
            totals = cart_totals()
            if code and not totals["coupon"]:
                return jsonify({"ok": False, "message": "کد تخفیف معتبر نیست."}), 400
            return jsonify(
                {
                    "ok": True,
                    "message": "کد تخفیف اعمال شد." if code else "کد تخفیف حذف شد.",
                    "total_text": format_toman(totals["total"]),
                    "discount_text": format_toman(totals["discount"]),
                }
            )

        if action == "set_shipping":
            city = (data.get("city") or "").strip()
            method = (data.get("shipping_method") or "").strip()
            st["city"] = city
            st["shipping_method"] = method
            session["cart_state"] = st
            totals = cart_totals()
            return jsonify(
                {
                    "ok": True,
                    "shipping_text": format_toman(totals["shipping_cost"]),
                    "eta_days": totals["eta_days"],
                    "total_text": format_toman(totals["total"]),
                }
            )

        return jsonify({"ok": False, "message": "عملیات نامعتبر است."}), 400

    if request.method == "POST":
        guard = login_required()
        if guard is not None:
            return guard
        action = (request.form.get("action") or "").strip().lower()
        st = _cart_state()

        if action == "update_cart":
            for key in list(st["items"].keys()):
                field = f"qty_{key}"
                if field not in request.form:
                    continue
                try:
                    qty = int(request.form.get(field))
                except (TypeError, ValueError):
                    continue
                if qty <= 0:
                    st["items"].pop(key, None)
                else:
                    st["items"][key] = qty
            session["cart_state"] = st
            flash("سبد خرید بروزرسانی شد.", "success")
            return redirect(url_for("cart.cart"))

        if action == "apply_coupon":
            code = (request.form.get("coupon_code") or "").strip().upper()
            st["coupon_code"] = code
            session["cart_state"] = st
            totals = cart_totals()
            if code and not totals["coupon"]:
                flash("کد تخفیف معتبر نیست.", "error")
            else:
                flash("کد تخفیف اعمال شد." if code else "کد تخفیف حذف شد.", "success")
            return redirect(url_for("cart.cart"))

        if action == "set_shipping":
            city = (request.form.get("city") or "").strip()
            method = (request.form.get("shipping_method") or "").strip()
            st["city"] = city
            st["shipping_method"] = method
            session["cart_state"] = st
            flash("اطلاعات ارسال بروزرسانی شد.", "success")
            return redirect(url_for("cart.cart"))

        flash("درخواست نامعتبر است.", "error")
        return redirect(url_for("cart.cart"))

    if not session.get("user_id"):
        return render_template("cart.html", items=[], total=0, totals=None)

    totals = cart_totals()
    cities = [row[0] for row in db.session.query(ShippingRate.city).distinct().order_by(ShippingRate.city.asc()).all()]
    return render_template("cart.html", totals=totals, cities=cities)


@bp.route("/checkout", methods=["GET", "POST"])
def checkout():
    guard = login_required()
    if guard is not None:
        return guard

    totals = cart_totals()
    if not totals["items"]:
        flash("سبد خرید خالی است.", "error")
        return redirect(url_for("products.products"))

    user = current_user()
    st = _cart_state()

    if request.method == "POST":
        customer_name = (request.form.get("customer_name") or "").strip()
        address = (request.form.get("address") or "").strip()
        city = (request.form.get("city") or "").strip()
        phone = (request.form.get("phone") or "").strip()
        shipping_method = (request.form.get("shipping_method") or "").strip()

        if not customer_name or not address or not city or not phone or shipping_method not in {"post", "courier"}:
            flash("تمام فیلدها الزامی است.", "error")
            cities = [row[0] for row in db.session.query(ShippingRate.city).distinct().order_by(ShippingRate.city.asc()).all()]
            return render_template("checkout.html", totals=totals, form=request.form, cities=cities)

        shipping_cost, eta_days = _calc_shipping(city, shipping_method)
        if shipping_cost <= 0:
            flash("برای این شهر/روش ارسال، نرخ ارسال تعریف نشده است.", "error")
            cities = [row[0] for row in db.session.query(ShippingRate.city).distinct().order_by(ShippingRate.city.asc()).all()]
            return render_template("checkout.html", totals=totals, form=request.form, cities=cities)

        subtotal = totals["subtotal"]
        discount_amount = totals["discount"]
        total_price = max(0, subtotal - discount_amount) + shipping_cost

        order = Order(
            user_id=user.id,
            customer_name=customer_name,
            address=address,
            city=city,
            phone=phone,
            shipping_method=shipping_method,
            shipping_cost=shipping_cost,
            discount_code=totals["coupon"].code if totals["coupon"] else None,
            discount_amount=discount_amount,
            total_price=total_price,
            status="درحال پردازش",
            tracking_code=None,
        )
        db.session.add(order)
        db.session.flush()

        for item in totals["items"]:
            v = item["variant"]
            if item["quantity"] > v.stock:
                db.session.rollback()
                flash("یکی از کالاها موجودی کافی ندارد. سبد خرید را بروزرسانی کنید.", "error")
                return redirect(url_for("cart.cart"))
            v.stock -= int(item["quantity"])
            oi = OrderItem(
                order_id=order.id,
                product_id=item["product"].id,
                variant_id=v.id,
                product_name=item["product"].name,
                variant_desc=v.label(),
                unit_price=item["unit_price"],
                quantity=item["quantity"],
                line_total=item["line_total"],
            )
            db.session.add(oi)

        if totals["coupon"]:
            totals["coupon"].used_count += 1

        order.tracking_code = f"ORD-{order.id:06d}-{secrets.token_hex(2).upper()}"
        db.session.commit()

        session["cart_state"] = {"items": {}, "coupon_code": "", "city": city, "shipping_method": shipping_method}
        return render_template("checkout_success.html", tracking_code=order.tracking_code, order=order)

    cities = [row[0] for row in db.session.query(ShippingRate.city).distinct().order_by(ShippingRate.city.asc()).all()]
    prefill = {
        "customer_name": user.username,
        "address": "",
        "city": st.get("city") or (cities[0] if cities else ""),
        "phone": "",
        "shipping_method": st.get("shipping_method") or "post",
    }
    return render_template("checkout.html", totals=totals, form=prefill, cities=cities)


@bp.route("/my-orders")
def my_orders():
    guard = login_required()
    if guard is not None:
        return guard
    user = current_user()
    orders = Order.query.filter_by(user_id=user.id).order_by(Order.created_at.desc()).all()
    return render_template("my_orders.html", orders=orders)
