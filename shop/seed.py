import secrets

from werkzeug.security import generate_password_hash

from .extensions import db
from .models import Category, Coupon, Product, ProductVariant, ShippingRate, User


def ensure_seeded():
    db.create_all()

    if not Category.query.first():
        categories = [
            Category(name="الکترونیک", slug="electronics"),
            Category(name="پوشاک", slug="clothing"),
            Category(name="کتاب", slug="books"),
        ]
        db.session.add_all(categories)
        db.session.commit()

    if not User.query.filter_by(username="admin").first():
        admin = User(
            username="admin",
            email="admin@example.com",
            password_hash=generate_password_hash("123456"),
            role="admin",
            is_active=True,
        )
        db.session.add(admin)
        db.session.commit()

    if not Coupon.query.filter_by(code="WELCOME10").first():
        db.session.add(Coupon(code="WELCOME10", kind="percent", amount=10, active=True))
        db.session.commit()

    if not ShippingRate.query.first():
        rates = [
            ShippingRate(city="تهران", method="courier", cost=60000, eta_days=1),
            ShippingRate(city="تهران", method="post", cost=45000, eta_days=2),
            ShippingRate(city="اصفهان", method="post", cost=55000, eta_days=3),
            ShippingRate(city="اصفهان", method="courier", cost=75000, eta_days=2),
            ShippingRate(city="شیراز", method="post", cost=60000, eta_days=4),
            ShippingRate(city="شیراز", method="courier", cost=80000, eta_days=3),
        ]
        db.session.add_all(rates)
        db.session.commit()

    if not Product.query.first():
        electronics = Category.query.filter_by(slug="electronics").first()
        clothing = Category.query.filter_by(slug="clothing").first()
        books = Category.query.filter_by(slug="books").first()

        products = [
            Product(
                name="هدفون بلوتوثی مدل Mini",
                price=690000,
                description="هدفون سبک و کاربردی با اتصال بلوتوث و میکروفون داخلی. مناسب استفاده روزمره.",
                category_id=electronics.id,
                image_url="https://picsum.photos/seed/headphone/900/600",
                image_thumb_url="https://picsum.photos/seed/headphone/500/340",
            ),
            Product(
                name="پاوربانک 10000mAh",
                price=850000,
                description="پاوربانک با ظرفیت مناسب و خروجی سریع. مناسب سفر و استفاده روزانه.",
                category_id=electronics.id,
                image_url="https://picsum.photos/seed/powerbank/900/600",
                image_thumb_url="https://picsum.photos/seed/powerbank/500/340",
            ),
            Product(
                name="تی‌شرت ساده پنبه‌ای",
                price=320000,
                description="تی‌شرت مینیمال از جنس پنبه با کیفیت مناسب. قابل استفاده در استایل روزمره.",
                category_id=clothing.id,
                image_url="https://picsum.photos/seed/tshirt/900/600",
                image_thumb_url="https://picsum.photos/seed/tshirt/500/340",
            ),
            Product(
                name="هودی کلاسیک",
                price=980000,
                description="هودی راحت با پارچه گرم. مناسب فصل‌های خنک و استایل اسپرت.",
                category_id=clothing.id,
                image_url="https://picsum.photos/seed/hoodie/900/600",
                image_thumb_url="https://picsum.photos/seed/hoodie/500/340",
            ),
            Product(
                name="کتاب یادگیری پایتون",
                price=540000,
                description="یک کتاب آموزشی برای شروع پایتون همراه با مثال‌های عملی و پروژه‌های کوچک.",
                category_id=books.id,
                image_url="https://picsum.photos/seed/pythonbook/900/600",
                image_thumb_url="https://picsum.photos/seed/pythonbook/500/340",
            ),
            Product(
                name="کتاب طراحی رابط کاربری",
                price=610000,
                description="مبانی UI/UX و اصول طراحی کاربردی برای وب و موبایل. مناسب علاقه‌مندان طراحی.",
                category_id=books.id,
                image_url="https://picsum.photos/seed/uibook/900/600",
                image_thumb_url="https://picsum.photos/seed/uibook/500/340",
            ),
        ]
        db.session.add_all(products)
        db.session.commit()

        variant_rows = []
        for p in products:
            if p.category.slug == "clothing":
                variant_rows.extend(
                    [
                        ProductVariant(product_id=p.id, color="مشکی", size="M", stock=12),
                        ProductVariant(product_id=p.id, color="مشکی", size="L", stock=8),
                        ProductVariant(product_id=p.id, color="سفید", size="M", stock=6),
                    ]
                )
            elif p.category.slug == "electronics":
                variant_rows.extend(
                    [
                        ProductVariant(product_id=p.id, color="مشکی", size="استاندارد", stock=10),
                        ProductVariant(product_id=p.id, color="سفید", size="استاندارد", stock=7),
                    ]
                )
            else:
                variant_rows.append(ProductVariant(product_id=p.id, color="—", size="—", stock=30))

        for v in variant_rows:
            if not v.sku:
                v.sku = f"SKU-{secrets.token_hex(4).upper()}"
        db.session.add_all(variant_rows)
        db.session.commit()
