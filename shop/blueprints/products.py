from flask import Blueprint, flash, redirect, render_template, request, url_for

from ..extensions import db
from ..models import Category, Product, ProductVariant, Review, product_avg_rating_map, product_search_query
from .auth import current_user, login_required


bp = Blueprint("products", __name__)


def _categories():
    return Category.query.order_by(Category.created_at.asc()).all()


@bp.route("/")
def home():
    featured = Product.query.filter(Product.is_active.is_(True)).order_by(Product.created_at.desc()).limit(6).all()
    ratings = product_avg_rating_map([p.id for p in featured])
    return render_template("home.html", featured=featured, ratings=ratings)


@bp.route("/products")
def products():
    q = (request.args.get("q") or "").strip()
    category = (request.args.get("category") or "").strip()

    items = product_search_query(q=q, category_slug=category).order_by(Product.created_at.desc()).all()
    categories = _categories()
    ratings = product_avg_rating_map([p.id for p in items])

    return render_template(
        "products.html",
        products=items,
        q=q,
        category=category,
        categories=categories,
        ratings=ratings,
    )


@bp.route("/product/<int:product_id>", methods=["GET", "POST"])
def product_detail(product_id):
    product = Product.query.get_or_404(product_id)
    if not product.is_active:
        return render_template("error.html", title="ناموجود", message="این محصول در حال حاضر فعال نیست."), 404

    user = current_user()

    if request.method == "POST":
        guard = login_required()
        if guard is not None:
            return guard

        rating_raw = (request.form.get("rating") or "").strip()
        comment = (request.form.get("comment") or "").strip()
        try:
            rating = int(rating_raw)
        except ValueError:
            rating = 0

        if rating < 1 or rating > 5 or len(comment) < 5:
            flash("امتیاز (۱ تا ۵) و متن نظر (حداقل ۵ کاراکتر) الزامی است.", "error")
            return redirect(url_for("products.product_detail", product_id=product.id))

        existing = Review.query.filter_by(user_id=user.id, product_id=product.id).first()
        if existing:
            existing.rating = rating
            existing.comment = comment
            existing.is_approved = True
            db.session.commit()
            flash("نظر شما بروزرسانی شد.", "success")
            return redirect(url_for("products.product_detail", product_id=product.id))

        review = Review(user_id=user.id, product_id=product.id, rating=rating, comment=comment, is_approved=True)
        db.session.add(review)
        db.session.commit()
        flash("نظر شما ثبت شد.", "success")
        return redirect(url_for("products.product_detail", product_id=product.id))

    variants = ProductVariant.query.filter_by(product_id=product.id).order_by(ProductVariant.created_at.asc()).all()
    reviews = (
        Review.query.filter_by(product_id=product.id, is_approved=True)
        .order_by(Review.created_at.desc())
        .limit(20)
        .all()
    )
    user_review = None
    if user:
        user_review = Review.query.filter_by(product_id=product.id, user_id=user.id).first()

    related = (
        Product.query.filter(
            Product.category_id == product.category_id,
            Product.id != product.id,
            Product.is_active.is_(True),
        )
        .order_by(Product.created_at.desc())
        .limit(6)
        .all()
    )
    related_ratings = product_avg_rating_map([p.id for p in related])

    return render_template(
        "product_detail.html",
        product=product,
        variants=variants,
        reviews=reviews,
        user_review=user_review,
        related=related,
        related_ratings=related_ratings,
    )
