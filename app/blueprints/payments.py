# app/blueprints/payments.py
from datetime import date
from flask import Blueprint, render_template, request, redirect, url_for, flash, g
from sqlalchemy import func, text  # <-- needed for aggregates / DATE_FORMAT etc.
from ..extensions import db
from ..models import Payment, Student

bp = Blueprint("payments", __name__, url_prefix="/payments")

@bp.route("/", methods=["GET", "POST"])
def payments_view():
    branch = getattr(g, "current_branch", None)
    branch_filter = (Student.branch_id == branch.id) if branch else True

    if request.method == "POST":
        student_id = request.form.get("student_id", type=int)
        amount = request.form.get("amount", type=int)
        month_for_str = request.form.get("month_for")  # "YYYY-MM"
        method = request.form.get("method")
        notes = request.form.get("notes")

        if not (student_id and month_for_str and amount is not None):
            flash("Missing required fields.", "danger")
            return redirect(url_for("payments.payments_view"))

        y, m = month_for_str.split("-")
        month_for = date(int(y), int(m), 1)

        p = Payment(
            student_id=student_id,
            amount=amount,
            month_for=month_for,
            method=method,
            notes=notes,
            paid_on=date.today(),
        )
        db.session.add(p)

        # advance student's last_paid_month if newer
        st = Student.query.get(student_id)
        if st and (st.last_paid_month is None or month_for > st.last_paid_month):
            st.last_paid_month = month_for

        db.session.commit()
        flash("Payment saved.", "success")
        return redirect(url_for("payments.payments_view"))

    students = Student.query.filter(branch_filter).order_by(Student.name.asc()).all()
    rows = (
        db.session.query(Payment, Student)
        .join(Student, Student.id == Payment.student_id)
        .filter(branch_filter)
        .order_by(Payment.paid_on.desc(), Payment.id.desc())
        .limit(50)
        .all()
    )
    return render_template("payments.html", students=students, rows=rows)

# Optional: keep old links alive if some template still points to payments.dues
@bp.get("/dues", endpoint="dues")
def dues_compat_redirect():
    return redirect(url_for("dues.list_dues"))

@bp.get("/reports")
def reports():
    branch = getattr(g, "current_branch", None)
    branch_filter = (Student.branch_id == branch.id) if branch else True

    # last 12 months totals
    monthly = (
        db.session.query(
            func.date_format(Payment.paid_on, "%Y-%m").label("month"),
            func.coalesce(func.sum(Payment.amount), 0).label("total"),
        )
        .join(Student, Student.id == Payment.student_id)
        .filter(branch_filter)
        .group_by(text("month"))
        .order_by(text("month DESC"))
        .limit(12)
        .all()
    )

    first_day = date.today().replace(day=1)
    year_start = date(date.today().year, 1, 1)

    month_total = (
        db.session.query(func.coalesce(func.sum(Payment.amount), 0))
        .join(Student, Student.id == Payment.student_id)
        .filter(branch_filter, Payment.paid_on >= first_day)
        .scalar()
        or 0
    )

    year_total = (
        db.session.query(func.coalesce(func.sum(Payment.amount), 0))
        .join(Student, Student.id == Payment.student_id)
        .filter(branch_filter, Payment.paid_on >= year_start)
        .scalar()
        or 0
    )

    recent = (
        db.session.query(Payment, Student)
        .join(Student, Student.id == Payment.student_id)
        .filter(branch_filter)
        .order_by(Payment.paid_on.desc(), Payment.id.desc())
        .limit(20)
        .all()
    )

    return render_template(
        "reports.html",
        monthly=monthly,
        month_total=month_total,
        year_total=year_total,
        recent=recent,
    )
