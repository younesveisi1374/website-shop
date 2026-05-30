import time

from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from ..extensions import db
from ..models import User


bp = Blueprint("auth", __name__)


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


def login_user(user):
    session["user_id"] = user.id
    session["username"] = user.username


def logout_user():
    session.pop("user_id", None)
    session.pop("username", None)
    session["cart"] = {}


def current_user():
    user_id = session.get("user_id")
    if not user_id:
        return None
    return User.query.get(int(user_id))


def login_required():
    if not session.get("user_id"):
        flash("برای ادامه ابتدا وارد شوید.", "error")
        return redirect(url_for("auth.login", next=request.path))
    user = current_user()
    if not user or not user.is_active:
        logout_user()
        flash("حساب کاربری شما غیرفعال است.", "error")
        return redirect(url_for("auth.login"))
    return None


@bp.route("/register", methods=["GET", "POST"])
def register():
    if session.get("user_id"):
        return redirect(url_for("products.home"))

    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        password2 = request.form.get("password2") or ""

        errors = []
        if len(username) < 3:
            errors.append("نام کاربری باید حداقل ۳ کاراکتر باشد.")
        if "@" not in email or "." not in email:
            errors.append("ایمیل معتبر نیست.")
        if len(password) < 6:
            errors.append("رمز عبور باید حداقل ۶ کاراکتر باشد.")
        if password != password2:
            errors.append("تکرار رمز عبور یکسان نیست.")

        if User.query.filter((User.username == username) | (User.email == email)).first():
            errors.append("این نام کاربری یا ایمیل قبلاً ثبت شده است.")

        if errors:
            for e in errors:
                flash(e, "error")
            return render_template("register.html", form={"username": username, "email": email})

        user = User(
            username=username,
            email=email,
            password_hash=generate_password_hash(password),
            role="customer",
            is_active=True,
        )
        db.session.add(user)
        db.session.commit()

        login_user(user)
        flash("ثبت‌نام با موفقیت انجام شد.", "success")
        return redirect(url_for("products.home"))

    return render_template("register.html", form={"username": "", "email": ""})


@bp.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id"):
        return redirect(url_for("products.home"))

    next_url = (request.args.get("next") or "").strip()
    if request.method == "POST":
        username_or_email = (request.form.get("username_or_email") or "").strip()
        password = request.form.get("password") or ""
        next_url = (request.form.get("next") or next_url).strip()

        scope_key = f"user:{_client_key()}:{username_or_email.lower()}"
        locked, remaining = _is_locked(scope_key)
        if locked:
            flash(f"ورود موقتاً قفل است. {remaining} ثانیه دیگر تلاش کنید.", "error")
            return render_template("login.html", form={"username_or_email": username_or_email}, next=next_url)

        user = User.query.filter(
            (User.username == username_or_email) | (User.email == username_or_email.lower())
        ).first()
        if not user or not check_password_hash(user.password_hash, password) or not user.is_active:
            _register_failure(scope_key)
            flash("نام کاربری/ایمیل یا رمز عبور اشتباه است.", "error")
            return render_template("login.html", form={"username_or_email": username_or_email}, next=next_url)

        login_user(user)
        flash("ورود انجام شد.", "success")
        return redirect(next_url or url_for("products.home"))

    return render_template("login.html", form={"username_or_email": ""}, next=next_url)


@bp.route("/logout")
def logout():
    logout_user()
    flash("خروج انجام شد.", "success")
    return redirect(url_for("products.home"))
