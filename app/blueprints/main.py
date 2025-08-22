# app/blueprints/main.py
from flask import (
    Blueprint, render_template, request, redirect, url_for,
    flash, jsonify, session, g
)
from datetime import date, timedelta, datetime
from sqlalchemy import extract, func, text, or_, and_
from sqlalchemy.exc import IntegrityError, SQLAlchemyError, InvalidRequestError
from app.extensions import db
from app.models import Student, Shift, Assignment, Payment, Branch, LibrarySettings
from app.bootstrap import get_current_branch


bp = Blueprint("main", __name__)

@bp.get("/")
def root():
    return redirect(url_for("main.dashboard"))

@bp.get("/dashboard")
def dashboard():
    branch = get_current_branch()
    # All shifts for this branch
    shifts = Shift.query.filter_by(branch_id=branch.id).order_by(Shift.start_time).all()

    # Selected shift (first if none chosen)
    shift_id = request.args.get("shift_id", type=int)
    current_shift = (
        Shift.query.filter_by(id=shift_id, branch_id=branch.id).first()
        if shift_id else (shifts[0] if shifts else None)
    )

    # Seat capacity & occupancy
    seat_count = branch.seat_capacity or 50
    occupied = {}
    if current_shift:
        rows = (
            db.session.query(Assignment, Student)
            .join(Student, Student.id == Assignment.student_id)
            .filter(Assignment.shift_id == current_shift.id, Assignment.is_active == True)
            .all()
        )
        for a, s in rows:
            if 1 <= a.seat_id <= seat_count:
                occupied[a.seat_id] = s

    students = Student.query.filter_by(branch_id=branch.id).order_by(Student.name).all()

    return render_template(
        "dashboard.html",
        shifts=shifts,
        current_shift=current_shift,
        seat_count=seat_count,
        occupied=occupied,
        students=students,
        current_branch=branch,
    )

@bp.get("/dashboard/metrics")
def dashboard_metrics():
    """Return metrics fragment used by the dashboard (AJAX)."""
    branch = getattr(g, "current_branch", None)
    if not branch:
        # Safety: still render the partial with zeros to avoid 500s
        return render_template(
            "partials/_metrics.html",
            metrics={
                "total_students": 0,
                "total_suspended": 0,
                "gender": {"male": 0, "female": 0, "other": 0},
                "total_received": 0,
                "total_dues": 0,
                "amount_in_library": 0,
                "expirations": {"within_month": 0, "soon_1_3": 0, "soon_4_7": 0},
            },
            recent_students=[],
        )

    today = date.today()

    # Counts scoped to current branch
    total_students = Student.query.filter_by(branch_id=branch.id).count()
    total_suspended = (
        Student.query
        .filter(
            Student.branch_id == branch.id,
            Student.validity_to.isnot(None),
            Student.validity_to < today,
        )
        .count()
    )

    male = Student.query.filter_by(branch_id=branch.id, gender="Male").count()
    female = Student.query.filter_by(branch_id=branch.id, gender="Female").count()
    other = (
        Student.query
        .filter(
            Student.branch_id == branch.id,
            or_(Student.gender.is_(None), ~Student.gender.in_(["Male", "Female"])),
        )
        .count()
    )

    total_received = (
        db.session.query(func.coalesce(func.sum(Payment.amount), 0))
        .join(Student, Student.id == Payment.student_id)
        .filter(Student.branch_id == branch.id)
        .scalar()
        or 0
    )

    amount_in_library = (
        db.session.query(func.coalesce(func.sum(Student.monthly_fee), 0))
        .filter(Student.branch_id == branch.id)
        .scalar()
        or 0
    )

    # Total dues (as of current month)
    tm = date(today.year, today.month, 1)
    total_dues = 0
    for s in Student.query.filter_by(branch_id=branch.id).all():
        fee = s.monthly_fee or 0
        if fee <= 0:
            continue
        if s.last_paid_month:
            months_due = max(
                0,
                (tm.year - s.last_paid_month.year) * 12 + (tm.month - s.last_paid_month.month),
            )
        else:
            months_due = 1
        total_dues += months_due * fee

    # Expiring passes
    soon_1_3 = (
        db.session.query(func.count())
        .select_from(Student)
        .filter(
            Student.branch_id == branch.id,
            Student.validity_to.between(today, today + timedelta(days=3)),
        )
        .scalar()
        or 0
    )
    soon_4_7 = (
        db.session.query(func.count())
        .select_from(Student)
        .filter(
            Student.branch_id == branch.id,
            Student.validity_to.between(today + timedelta(days=4), today + timedelta(days=7)),
        )
        .scalar()
        or 0
    )
    within_month = (
        db.session.query(func.count())
        .select_from(Student)
        .filter(
            Student.branch_id == branch.id,
            Student.validity_to.isnot(None),
            extract('month', Student.validity_to) == today.month,
            extract('year',  Student.validity_to) == today.year,
            Student.validity_to >= today,
        )
        .scalar()
        or 0
    )

    # Recent admissions (last 24h) — portable across MySQL/Postgres
    recent_students = (
        Student.query
        .filter(
            Student.branch_id == branch.id,
            Student.created_at >= (datetime.utcnow() - timedelta(days=1)),
        )
        .order_by(Student.created_at.desc())
        .limit(10)
        .all()
    )

    metrics = {
        "total_students": int(total_students),
        "total_suspended": int(total_suspended),
        "gender": {"male": int(male), "female": int(female), "other": int(other)},
        "total_received": int(total_received),
        "total_dues": int(total_dues),
        "amount_in_library": int(amount_in_library),
        "expirations": {
            "within_month": int(within_month),
            "soon_1_3": int(soon_1_3),
            "soon_4_7": int(soon_4_7),
        },
    }

    return render_template("partials/_metrics.html", metrics=metrics, recent_students=recent_students)


# >>> KEEP ONLY THIS ONE definition; delete any other "/dashboard/shift-fragment" route <<<
@bp.get("/dashboard/shift-fragment", endpoint="dashboard_shift_fragment")
def dashboard_shift_fragment():
    branch = get_current_branch()
    shift_id = request.args.get("shift_id", type=int)

    current_shift = (
        Shift.query.filter_by(id=shift_id, branch_id=branch.id).first()
        if shift_id else None
    )

    seat_count = branch.seat_capacity or 50
    occupied = {}

    if current_shift:
        rows = (
            db.session.query(Assignment, Student)
            .join(Student, Student.id == Assignment.student_id)
            .filter(Assignment.shift_id == current_shift.id, Assignment.is_active == True)
            .all()
        )
        for a, s in rows:
            if 1 <= a.seat_id <= seat_count:
                occupied[a.seat_id] = s

    return render_template("partials/_seat_grid.html", seat_count=seat_count, occupied=occupied)

@bp.post("/assign-seat")
def assign_seat():
    student_id = request.form.get("student_id", type=int)
    seat_id    = request.form.get("seat_id", type=int)
    shift_id   = request.form.get("shift_id", type=int)

    if not (student_id and seat_id and shift_id):
        flash("Missing inputs for assignment", "danger")
        return redirect(url_for("main.dashboard"))

    # Current branch (for capacity check)
    branch = getattr(g, "current_branch", None)
    seat_capacity = branch.seat_capacity if branch else None

    try:
        # 1) Seat capacity / existence checks
        if seat_capacity and seat_id > seat_capacity:
            flash(f"Seat #{seat_id} exceeds branch capacity ({seat_capacity}).", "warning")
            return redirect(url_for("main.dashboard", shift_id=shift_id))

        # Ensure the seat row exists (FK to seats.id)
        seat_exists = db.session.execute(
            text("SELECT 1 FROM seats WHERE id=:i"), {"i": seat_id}
        ).scalar()
        if not seat_exists:
            db.session.execute(text("INSERT INTO seats(id) VALUES (:i)"), {"i": seat_id})

        # 2) Prevent same student having >1 active seat **in the same shift**
        already = (
            db.session.query(Assignment.id)
            .filter_by(student_id=student_id, shift_id=shift_id, is_active=True)
            .first()
        )
        if already:
            flash("This student already has a seat in this shift. Vacate it first.", "warning")
            return redirect(url_for("main.dashboard", shift_id=shift_id))

        # 3) Free the seat in this shift (if occupied)
        (
            db.session.query(Assignment)
            .filter_by(seat_id=seat_id, shift_id=shift_id, is_active=True)
            .update({"is_active": False, "end_date": date.today()})
        )

        # 4) Create new active assignment
        db.session.add(
            Assignment(
                student_id=student_id,
                seat_id=seat_id,
                shift_id=shift_id,
                is_active=True,
                start_date=date.today(),
            )
        )

        db.session.commit()
        flash("Seat assigned.", "success")
    except IntegrityError:
        db.session.rollback()
        flash("Database constraint error while assigning seat.", "danger")
    except (InvalidRequestError, SQLAlchemyError) as e:
        db.session.rollback()
        flash(f"Database error: {e.__class__.__name__}", "danger")

    return redirect(url_for("main.dashboard", shift_id=shift_id))


@bp.post("/vacate-seat")
def vacate_seat():
    seat_id = request.form.get("seat_id", type=int)
    shift_id = request.form.get("shift_id", type=int)
    if not (seat_id and shift_id):
        flash("Missing seat/shift to vacate", "danger")
        return redirect(url_for("main.dashboard"))

    (
        db.session.query(Assignment)
        .filter_by(seat_id=seat_id, shift_id=shift_id, is_active=True)
        .update({"is_active": False, "end_date": date.today()})
    )
    db.session.commit()
    flash("Seat vacated", "success")
    return redirect(url_for("main.dashboard", shift_id=shift_id))

@bp.get("/contact")
def contact():
    """Simple contact page used by base.html nav."""
    ls = LibrarySettings.query.get(1)
    phone = ls.contact_phone if ls else None
    return render_template("contact.html", phone=phone)