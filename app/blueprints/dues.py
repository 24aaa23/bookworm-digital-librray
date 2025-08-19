# app/blueprints/dues.py
from flask import Blueprint, render_template, g, request
from sqlalchemy import func, text
from ..extensions import db
from ..models import Student

bp = Blueprint("dues", __name__, url_prefix="/dues")

@bp.get("/")
def list_dues():
    """
    Lists dues per student. If MySQL view `v_dues` exists we use it; otherwise
    we compute dues inline from Student.monthly_fee and last_paid_month.
    Branch is taken from ?branch_id=… or g.current_branch if set.
    """
    # figure out branch
    branch_id = request.args.get("branch_id", type=int) \
        or (getattr(getattr(g, "current_branch", None), "id", None))

    # try the view first
    try:
        sql = """
            SELECT
              s.id   AS student_id,
              s.name AS name,
              s.phone AS phone,
              v.months_due,
              v.amount_due
            FROM v_dues v
            JOIN students s ON s.id = v.student_id
        """
        params = {}
        if branch_id:
            sql += " WHERE s.branch_id = :bid"
            params["bid"] = branch_id
        sql += " ORDER BY v.amount_due DESC, s.name ASC"
        rows = db.session.execute(text(sql), params).fetchall()
    except Exception:
        # Fallback: compute months_due & amount_due in SQLA (MySQL functions)
        cm = func.date_format(func.curdate(), "%Y%m")
        months_due = func.greatest(
            0,
            func.period_diff(cm, func.date_format(Student.last_paid_month, "%Y%m"))
        )
        amount_due = func.greatest(0, months_due * func.coalesce(Student.monthly_fee, 0))

        q = (
            db.session.query(
                Student.id.label("student_id"),
                Student.name.label("name"),
                Student.phone.label("phone"),
                months_due.label("months_due"),
                amount_due.label("amount_due"),
            )
            .filter(func.coalesce(Student.monthly_fee, 0) > 0)
        )
        if branch_id:
            q = q.filter(Student.branch_id == branch_id)

        rows = q.order_by(text("amount_due DESC"), Student.name.asc()).all()

    return render_template("dues.html", rows=rows)
