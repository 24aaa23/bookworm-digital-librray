from flask import Blueprint, render_template, request, redirect, url_for, flash, g
from datetime import datetime
from sqlalchemy import or_
from ..extensions import db
from ..models import Student, Shift, Payment, Assignment, LibrarySettings

bp = Blueprint("students", __name__)

@bp.get("/")
def list():
    branch = g.current_branch
    q = request.args.get("q", "").strip()
    qry = Student.query.filter_by(branch_id=branch.id)
    if q:
        like = f"%{q}%"
        qry = qry.filter(or_(Student.name.ilike(like), Student.phone.ilike(like)))
    rows = qry.order_by(Student.name).all()
    return render_template("students.html", students=rows)

@bp.route("/new", methods=["GET","POST"])
def new_student():
    if request.method == "POST":
        branch = g.current_branch
        s = Student(
            name=request.form.get("name") or "",
            phone=request.form.get("phone"),
            monthly_fee=request.form.get("monthly_fee", type=int) or 0,
            gender=request.form.get("gender") or None,
            address=request.form.get("address") or None,
            photo_url=request.form.get("photo_url") or None,
            reserved=bool(request.form.get("reserved")),
            branch_id=branch.id
        )
        vf = request.form.get("validity_from")
        vt = request.form.get("validity_to")
        if vf: s.validity_from = datetime.strptime(vf, "%Y-%m-%d").date()
        if vt: s.validity_to = datetime.strptime(vt, "%Y-%m-%d").date()
        db.session.add(s); db.session.commit()
        flash("Student added", "success")
        return redirect(url_for("students.list"))
    shifts = Shift.query.filter_by(branch_id=g.current_branch.id).order_by(Shift.start_time).all()
    return render_template("student_form.html", student=None, shifts=shifts)

@bp.route("/<int:student_id>/edit", methods=["GET","POST"])
def edit_student(student_id):
    s = Student.query.get_or_404(student_id)
    if request.method == "POST":
        s.name = request.form.get("name") or s.name
        s.phone = request.form.get("phone")
        s.monthly_fee = request.form.get("monthly_fee", type=int) or 0
        s.gender = request.form.get("gender") or None
        s.address = request.form.get("address") or None
        s.photo_url = request.form.get("photo_url") or None
        vf = request.form.get("validity_from")
        vt = request.form.get("validity_to")
        s.reserved = bool(request.form.get("reserved"))
        s.validity_from = datetime.strptime(vf, "%Y-%m-%d").date() if vf else None
        s.validity_to = datetime.strptime(vt, "%Y-%m-%d").date() if vt else None
        db.session.commit()
        flash("Student updated", "success")
        return redirect(url_for("students.list"))
    shifts = Shift.query.filter_by(branch_id=g.current_branch.id).order_by(Shift.start_time).all()
    return render_template("student_form.html", student=s, shifts=shifts)

@bp.post("/<int:student_id>/delete")
def delete_student(student_id):
    s = Student.query.get_or_404(student_id)
    db.session.delete(s); db.session.commit()
    flash("Student deleted", "success")
    return redirect(url_for("students.list"))

@bp.get("/<int:student_id>/profile")
def student_profile(student_id):
    s = Student.query.get_or_404(student_id)
    active_assignments = Assignment.query.filter_by(student_id=s.id, is_active=True).all()
    payments = Payment.query.filter_by(student_id=s.id).order_by(Payment.paid_on.desc()).all()

    from ..models import this_month_start
    tm = this_month_start()
    fee = s.monthly_fee or 0
    if s.last_paid_month:
        m = (tm.year - s.last_paid_month.year)*12 + (tm.month - s.last_paid_month.month)
        m = max(0, m)
    else:
        m = 1 if fee > 0 else 0
    dues = {'months_due': m, 'amount_due': m * fee}

    return render_template('student_profile.html', student=s,
                           active_assignments=active_assignments, payments=payments, dues=dues)

@bp.get('/<int:student_id>/toggle-disable')
def toggle_disable(student_id):
    s = Student.query.get_or_404(student_id)
    s.is_disabled = not bool(s.is_disabled)
    db.session.commit()
    flash('Student status updated', 'success')
    return redirect(url_for('students.student_profile', student_id=student_id))

@bp.route('/<int:student_id>/renew', methods=['GET','POST'])
def renew_validity(student_id):
    s = Student.query.get_or_404(student_id)
    if request.method == 'POST':
        new_to = request.form.get('validity_to')
        amount = request.form.get('amount', type=int) or 0
        method = request.form.get('method') or 'Cash'
        month_for = request.form.get('month_for')  # YYYY-MM

        if new_to:
            s.validity_to = datetime.strptime(new_to, '%Y-%m-%d').date()
        if month_for:
            try:
                mf = datetime.strptime(month_for + '-01', '%Y-%m-%d').date()
                p = Payment(student_id=s.id, amount=amount or (s.monthly_fee or 0),
                            month_for=mf, method=method, notes='Renewal')
                db.session.add(p)
                if not s.last_paid_month or s.last_paid_month < mf:
                    s.last_paid_month = mf
            except Exception:
                pass
        db.session.commit()
        flash('Validity renewed', 'success')
        return redirect(url_for('students.student_profile', student_id=student_id))
    shifts = Shift.query.filter_by(branch_id=g.current_branch.id).order_by(Shift.start_time).all()
    return render_template('student_form.html', student=s, shifts=shifts)

@bp.get('/<int:student_id>/id-card')
def student_id_card(student_id):
    s = Student.query.get_or_404(student_id)
    ls = LibrarySettings.query.get(1)
    brand = ls.brand_name if ls and ls.brand_name else 'Library'
    return render_template('id_card.html', student=s, brand_name=brand)
