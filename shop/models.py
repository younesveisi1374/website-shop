import json
from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, UniqueConstraint, func

from .extensions import db


def utcnow():
    return datetime.now(timezone.utc)


class Category(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    slug = db.Column(db.String(80), nullable=False, unique=True, index=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)

    products = db.relationship("Product", back_populates="category", lazy=True)


class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False, index=True)
    price = db.Column(db.Integer, nullable=False)
    description = db.Column(db.Text, nullable=False)
    category_id = db.Column(db.Integer, db.ForeignKey("category.id"), nullable=False, index=True)
    image_url = db.Column(db.String(500), nullable=False)
    image_thumb_url = db.Column(db.String(500), nullable=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True, index=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)

    category = db.relationship("Category", back_populates="products")
    variants = db.relationship("ProductVariant", back_populates="product", cascade="all, delete-orphan")
    reviews = db.relationship("Review", back_populates="product", cascade="all, delete-orphan")

    def avg_rating(self):
        if not self.reviews:
            return 0
        ratings = [r.rating for r in self.reviews if r.is_approved]
        if not ratings:
            return 0
        return sum(ratings) / len(ratings)

    def review_count(self):
        return len([r for r in self.reviews if r.is_approved])


class ProductVariant(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey("product.id"), nullable=False, index=True)
    color = db.Column(db.String(60), nullable=False)
    size = db.Column(db.String(60), nullable=False)
    stock = db.Column(db.Integer, nullable=False, default=0)
    sku = db.Column(db.String(80), nullable=True, unique=True, index=True)
    price_override = db.Column(db.Integer, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)

    product = db.relationship("Product", back_populates="variants")

    __table_args__ = (
        UniqueConstraint("product_id", "color", "size", name="uq_variant_product_color_size"),
        CheckConstraint("stock >= 0", name="ck_variant_stock_nonnegative"),
    )

    def effective_price(self):
        return self.price_override if self.price_override is not None else self.product.price

    def label(self):
        parts = []
        if self.color:
            parts.append(self.color)
        if self.size:
            parts.append(self.size)
        return " / ".join(parts) if parts else "—"


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(100), nullable=False, unique=True, index=True)
    email = db.Column(db.String(200), nullable=False, unique=True, index=True)
    password_hash = db.Column(db.String(300), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="customer", index=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True, index=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)

    orders = db.relationship("Order", back_populates="user", lazy=True)
    reviews = db.relationship("Review", back_populates="user", lazy=True)

    def can_admin(self):
        return self.is_active and self.role in {"admin", "staff"}


class Review(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    product_id = db.Column(db.Integer, db.ForeignKey("product.id"), nullable=False, index=True)
    rating = db.Column(db.Integer, nullable=False)
    comment = db.Column(db.Text, nullable=False)
    is_approved = db.Column(db.Boolean, nullable=False, default=True, index=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)

    user = db.relationship("User", back_populates="reviews")
    product = db.relationship("Product", back_populates="reviews")

    __table_args__ = (
        UniqueConstraint("user_id", "product_id", name="uq_review_user_product"),
        CheckConstraint("rating >= 1 AND rating <= 5", name="ck_review_rating_range"),
    )


class Coupon(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(40), nullable=False, unique=True, index=True)
    kind = db.Column(db.String(20), nullable=False)
    amount = db.Column(db.Integer, nullable=False)
    active = db.Column(db.Boolean, nullable=False, default=True, index=True)
    usage_limit = db.Column(db.Integer, nullable=True)
    used_count = db.Column(db.Integer, nullable=False, default=0)
    starts_at = db.Column(db.DateTime(timezone=True), nullable=True)
    ends_at = db.Column(db.DateTime(timezone=True), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)

    __table_args__ = (
        CheckConstraint("amount >= 0", name="ck_coupon_amount_nonnegative"),
    )

    def is_valid_now(self):
        if not self.active:
            return False
        now = utcnow()
        if self.starts_at and now < self.starts_at:
            return False
        if self.ends_at and now > self.ends_at:
            return False
        if self.usage_limit is not None and self.used_count >= self.usage_limit:
            return False
        return True

    def calc_discount(self, subtotal):
        if subtotal <= 0:
            return 0
        if self.kind == "percent":
            pct = max(0, min(100, int(self.amount)))
            return int(subtotal * pct / 100)
        if self.kind == "fixed":
            return min(subtotal, max(0, int(self.amount)))
        return 0


class ShippingRate(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    city = db.Column(db.String(120), nullable=False, index=True)
    method = db.Column(db.String(20), nullable=False, index=True)
    cost = db.Column(db.Integer, nullable=False)
    eta_days = db.Column(db.Integer, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)

    __table_args__ = (
        UniqueConstraint("city", "method", name="uq_shipping_city_method"),
        CheckConstraint("cost >= 0", name="ck_shipping_cost_nonnegative"),
        CheckConstraint("eta_days >= 0", name="ck_shipping_eta_nonnegative"),
    )


class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    customer_name = db.Column(db.String(200), nullable=False)
    address = db.Column(db.Text, nullable=False)
    city = db.Column(db.String(120), nullable=False, default="")
    phone = db.Column(db.String(50), nullable=False)
    shipping_method = db.Column(db.String(20), nullable=False)
    shipping_cost = db.Column(db.Integer, nullable=False, default=0)
    discount_code = db.Column(db.String(40), nullable=True)
    discount_amount = db.Column(db.Integer, nullable=False, default=0)
    total_price = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(50), nullable=False, default="درحال پردازش", index=True)
    tracking_code = db.Column(db.String(100), nullable=True, index=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)
    legacy_products = db.Column(db.Text, nullable=True)

    user = db.relationship("User", back_populates="orders")
    items = db.relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")

    def to_legacy_products_json(self):
        if self.legacy_products:
            return self.legacy_products
        snapshot = []
        for item in self.items:
            snapshot.append(
                {
                    "product_id": item.product_id,
                    "variant_id": item.variant_id,
                    "name": item.product_name,
                    "variant": item.variant_desc,
                    "price": item.unit_price,
                    "quantity": item.quantity,
                }
            )
        return json.dumps(snapshot, ensure_ascii=False)


class OrderItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("order.id"), nullable=False, index=True)
    product_id = db.Column(db.Integer, db.ForeignKey("product.id"), nullable=False, index=True)
    variant_id = db.Column(db.Integer, db.ForeignKey("product_variant.id"), nullable=True, index=True)
    product_name = db.Column(db.String(220), nullable=False)
    variant_desc = db.Column(db.String(120), nullable=False, default="")
    unit_price = db.Column(db.Integer, nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    line_total = db.Column(db.Integer, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)

    order = db.relationship("Order", back_populates="items")

    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_order_item_quantity_positive"),
        CheckConstraint("unit_price >= 0", name="ck_order_item_unit_price_nonnegative"),
        CheckConstraint("line_total >= 0", name="ck_order_item_line_total_nonnegative"),
    )


class ContactMessage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    email = db.Column(db.String(200), nullable=False)
    message = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)


def product_search_query(q=None, category_slug=None):
    query = Product.query.filter(Product.is_active.is_(True))
    if q:
        query = query.filter(Product.name.ilike(f"%{q}%"))
    if category_slug:
        query = query.join(Category).filter(Category.slug == category_slug)
    return query


def product_avg_rating_map(product_ids):
    if not product_ids:
        return {}
    rows = (
        db.session.query(Review.product_id, func.avg(Review.rating), func.count(Review.id))
        .filter(Review.product_id.in_(product_ids), Review.is_approved.is_(True))
        .group_by(Review.product_id)
        .all()
    )
    return {pid: {"avg": float(avg or 0), "count": int(cnt or 0)} for pid, avg, cnt in rows}
