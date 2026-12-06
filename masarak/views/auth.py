import re
from datetime import timedelta

from flask import Blueprint, current_app, flash, g, redirect, render_template, request, session, url_for

from ..models import PaymentMethod, User, UserPreference, Wallet, Place, db, now

bp = Blueprint("auth", __name__)
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^\+?[0-9 ]{9,15}$")


@bp.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(url_for("admin.dashboard" if g.user.role == "admin" else "customer.home"))
    error = None
    if request.method == "POST":
        ident = request.form.get("identifier", "").strip().lower()
        pw = request.form.get("password", "")
        u = User.query.filter((User.email == ident) | (User.phone == ident.replace(" ", ""))).first()
        if u and u.locked_until and u.locked_until > now():
            error = "Too many failed attempts. Try again in 15 minutes."
        elif not u or not u.check_password(pw):
            if u:
                u.failed_logins += 1
                if u.failed_logins >= 5:
                    u.locked_until, u.failed_logins = now() + timedelta(minutes=15), 0
                db.session.commit()
            error = "Email/phone or password is incorrect."
        elif u.status != "active":
            error = "This account is suspended. Contact support."
        else:
            u.failed_logins, u.locked_until = 0, None
            db.session.commit()
            session.clear()
            session["pending_user"] = u.id
            session["next"] = request.args.get("next") or ""
            return redirect(url_for("auth.otp"))
    return render_template("auth/login.html", error=error)


@bp.route("/register", methods=["GET", "POST"])
def register():
    error, form = None, request.form
    if request.method == "POST":
        name, email = form.get("name", "").strip(), form.get("email", "").strip().lower()
        phone, pw = form.get("phone", "").replace(" ", ""), form.get("password", "")
        if len(name) < 2:
            error = "Enter your full name."
        elif not EMAIL_RE.match(email):
            error = "Enter a valid email address."
        elif not PHONE_RE.match(phone):
            error = "Enter a valid phone number, for example +9665XXXXXXXX."
        elif len(pw) < 8:
            error = "Use at least 8 characters for the password."
        elif not form.get("terms"):
            error = "Accept the terms to create your account."
        elif User.query.filter((User.email == email) | (User.phone == phone)).first():
            error = "An account with this email or phone already exists."
        else:
            u = User(full_name=name, email=email, phone=phone, role="customer")
            u.set_password(pw)
            u.prefs = UserPreference(cuisines=[], home=Place.query.filter_by(code="olaya").first())
            u.wallet = Wallet(balance=0)
            db.session.add(u)
            db.session.flush()
            db.session.add(PaymentMethod(user_id=u.id, type="mada", gateway_token=f"tok_sbx_{u.id}m", last4="4821", is_default=True))
            db.session.commit()
            session.clear()
            session["pending_user"] = u.id
            return redirect(url_for("auth.otp"))
    return render_template("auth/register.html", error=error, form=form)


@bp.route("/otp", methods=["GET", "POST"])
def otp():
    uid = session.get("pending_user")
    if not uid:
        return redirect(url_for("auth.login"))
    u = db.session.get(User, uid)
    error = None
    if request.method == "POST":
        code = "".join(request.form.getlist("d")) or request.form.get("code", "")
        attempts = session.get("otp_attempts", 0) + 1
        session["otp_attempts"] = attempts
        if attempts > 5:
            session.clear()
            flash("Too many wrong codes. Sign in again.", "error")
            return redirect(url_for("auth.login"))
        if code != current_app.config["SANDBOX_SMS_CODE"]:
            error = "The code is incorrect. Check the SMS and try again."
        else:
            nxt = session.get("next")
            session.clear()
            session["user_id"] = u.id
            u.phone_verified = True
            db.session.commit()
            flash(f"Welcome, {u.first_name}", "ok")
            if u.role == "admin":
                return redirect(url_for("admin.dashboard"))
            return redirect(nxt if nxt and nxt.startswith("/") and not nxt.startswith("//") else url_for("customer.home"))
    return render_template("auth/otp.html", phone=u.phone, error=error, sandbox=current_app.config["SANDBOX_SMS_CODE"])


@bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("auth.login"))
