from sqlalchemy import text, func, or_
from ..extensions import db
from ..models import Student, Payment
from ..models import this_month_start

def compute_branch_metrics(branch_id: int):
    today = db.session.execute(text("SELECT CURDATE()")).scalar()

    total_students = Student.query.filter_by(branch_id=branch_id).count()
    total_suspended = (Student.query
                       .filter(Student.branch_id == branch_id,
                               Student.validity_to != None,
                               Student.validity_to < today)
                       .count())

    male = Student.query.filter_by(branch_id=branch_id, gender='Male').count()
    female = Student.query.filter_by(branch_id=branch_id, gender='Female').count()
    other = (Student.query
             .filter(Student.branch_id == branch_id)
             .filter(or_(Student.gender == None, ~Student.gender.in_(['Male', 'Female'])))
             .count())

    total_received = (db.session.query(func.coalesce(func.sum(Payment.amount), 0))
                      .join(Student, Student.id == Payment.student_id)
                      .filter(Student.branch_id == branch_id)
                      .scalar() or 0)

    amount_in_library = (db.session.query(func.coalesce(func.sum(Student.monthly_fee), 0))
                         .filter(Student.branch_id == branch_id)
                         .scalar() or 0)

    tm = this_month_start()
    total_dues = 0
    for s in Student.query.filter_by(branch_id=branch_id).all():
        fee = s.monthly_fee or 0
        if fee <= 0:
            continue
        if s.last_paid_month:
            months_due = (tm.year - s.last_paid_month.year) * 12 + (tm.month - s.last_paid_month.month)
            months_due = max(0, months_due)
        else:
            months_due = 1
        total_dues += months_due * fee

    soon_1_3 = db.session.execute(text("""
        SELECT COUNT(*) c FROM students
        WHERE branch_id = :bid AND validity_to BETWEEN CURDATE() AND DATE_ADD(CURDATE(), INTERVAL 3 DAY)
    """), {"bid": branch_id}).scalar() or 0

    soon_4_7 = db.session.execute(text("""
        SELECT COUNT(*) c FROM students
        WHERE branch_id = :bid AND validity_to BETWEEN DATE_ADD(CURDATE(), INTERVAL 4 DAY) AND DATE_ADD(CURDATE(), INTERVAL 7 DAY)
    """), {"bid": branch_id}).scalar() or 0

    within_month = db.session.execute(text("""
        SELECT COUNT(*) c FROM students
        WHERE branch_id = :bid AND validity_to >= CURDATE()
          AND MONTH(validity_to) = MONTH(CURDATE())
          AND YEAR(validity_to) = YEAR(CURDATE())
    """), {"bid": branch_id}).scalar() or 0

    recent_students = (Student.query
                       .filter(Student.branch_id == branch_id)
                       .filter(Student.created_at >= func.now() - text('INTERVAL 1 DAY'))
                       .order_by(Student.created_at.desc())
                       .limit(10).all())

    metrics = {
        'total_students': total_students,
        'total_suspended': total_suspended,
        'gender': {'male': male, 'female': female, 'other': other},
        'total_received': int(total_received),
        'total_dues': int(total_dues),
        'amount_in_library': int(amount_in_library),
        'expirations': {'within_month': within_month, 'soon_1_3': soon_1_3, 'soon_4_7': soon_4_7},
    }
    return metrics, recent_students
