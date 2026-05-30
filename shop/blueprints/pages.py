from flask import Blueprint, flash, redirect, render_template, request, url_for

from ..extensions import db
from ..models import ContactMessage


bp = Blueprint("pages", __name__)


@bp.route("/about")
def about():
    return render_template("about.html")


@bp.route("/contact", methods=["GET", "POST"])
def contact():
    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        email = (request.form.get("email") or "").strip()
        message = (request.form.get("message") or "").strip()

        if not name or not email or not message:
            flash("تمام فیلدها الزامی است.", "error")
            return render_template("contact.html", form={"name": name, "email": email, "message": message})

        if "@" not in email or "." not in email:
            flash("ایمیل معتبر نیست.", "error")
            return render_template("contact.html", form={"name": name, "email": email, "message": message})

        msg = ContactMessage(name=name, email=email, message=message)
        db.session.add(msg)
        db.session.commit()
        flash("پیام شما ثبت شد. به‌زودی پاسخ می‌دهیم.", "success")
        return redirect(url_for("pages.contact"))

    return render_template("contact.html", form={"name": "", "email": "", "message": ""})
