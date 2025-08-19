# app/models.py
from datetime import date
from sqlalchemy import text, func
from sqlalchemy.orm import relationship
from .extensions import db

# -----------------------------
# Models
# -----------------------------
class Student(db.Model):
    __tablename__ = "students"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(20))
    monthly_fee = db.Column(db.Integer, default=0)
    last_paid_month = db.Column(db.Date, nullable=True)

    # extra fields
    gender = db.Column(db.String(10))
    address = db.Column(db.Text)
    photo_url = db.Column(db.String(255))
    validity_from = db.Column(db.Date)
    validity_to = db.Column(db.Date)
    reserved = db.Column(db.Boolean, default=False)
    is_disabled = db.Column(db.Boolean, default=False)
    branch_id = db.Column(db.Integer, db.ForeignKey('branches.id'), nullable=True)
    created_at = db.Column(db.DateTime, server_default=func.current_timestamp())

    payments = relationship("Payment", backref="student", lazy=True)
    assignments = relationship("Assignment", backref="student", lazy=True)

class Branch(db.Model):
    __tablename__ = 'branches'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    address = db.Column(db.String(255))
    phone = db.Column(db.String(20))
    seat_capacity = db.Column(db.Integer, nullable=False, default=50)

class Shift(db.Model):
    __tablename__ = "shifts"
    id = db.Column(db.Integer, primary_key=True)
    # NOTE: not globally unique; uniqueness is per (branch_id, name)
    name = db.Column(db.String(50), nullable=False)
    start_time = db.Column(db.Time, nullable=False)
    end_time = db.Column(db.Time, nullable=False)
    fee = db.Column(db.Integer, nullable=False, default=0)
    branch_id = db.Column(db.Integer, db.ForeignKey('branches.id'), nullable=True)

    branch = relationship("Branch", backref=db.backref("shifts", lazy=True))

    __table_args__ = (
        db.UniqueConstraint('branch_id', 'name', name='uq_shifts_branch_name'),
    )

class Assignment(db.Model):
    __tablename__ = "assignments"
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("students.id"), nullable=False)
    seat_id = db.Column(db.Integer, nullable=False)
    shift_id = db.Column(db.Integer, db.ForeignKey("shifts.id"), nullable=False)
    is_active = db.Column(db.Boolean, default=True)
    start_date = db.Column(db.Date, default=date.today)
    end_date = db.Column(db.Date)

    shift = relationship("Shift")

class Payment(db.Model):
    __tablename__ = "payments"
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("students.id"), nullable=False)
    amount = db.Column(db.Integer, nullable=False)
    month_for = db.Column(db.Date, nullable=False)  # first day of month
    method = db.Column(db.String(30))
    notes = db.Column(db.String(255))
    paid_on = db.Column(db.Date, default=date.today)

class LibrarySettings(db.Model):
    __tablename__ = 'library_settings'
    id = db.Column(db.Integer, primary_key=True)
    brand_name = db.Column(db.String(120))
    logo_url = db.Column(db.String(255))
    receipt_footer = db.Column(db.String(255))
    contact_phone = db.Column(db.String(20))

class SmsTemplate(db.Model):
    __tablename__ = 'sms_templates'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), nullable=False)
    body = db.Column(db.Text, nullable=False)

class OptionalField(db.Model):
    __tablename__ = 'optional_fields'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), nullable=False)
    field_type = db.Column(db.String(10), default='text')
    is_required = db.Column(db.Boolean, default=False)

class StudentOptionalValue(db.Model):
    __tablename__ = 'student_optional_values'
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('students.id'), nullable=False)
    field_id = db.Column(db.Integer, db.ForeignKey('optional_fields.id'), nullable=False)
    value = db.Column(db.Text)

# -----------------------------
# Bootstrap / migrations (no Alembic)
# -----------------------------
def ensure_columns():
    """Idempotent MySQL-safe bootstrap: add missing columns, migrate indexes."""
    with db.engine.begin() as con:

        def has_col(table, col) -> bool:
            return con.execute(text("""
                SELECT COUNT(*) FROM information_schema.columns
                 WHERE table_schema = DATABASE()
                   AND table_name = :t AND column_name = :c
            """), {"t": table, "c": col}).scalar() > 0

        def add_col(table, ddl: str):
            con.execute(text(f"ALTER TABLE {table} ADD COLUMN {ddl}"))

        # students extras
        if not has_col('students', 'gender'):
            add_col('students', "gender VARCHAR(10) NULL")
        if not has_col('students', 'address'):
            add_col('students', "address TEXT NULL")
        if not has_col('students', 'photo_url'):
            add_col('students', "photo_url VARCHAR(255) NULL")
        if not has_col('students', 'validity_from'):
            add_col('students', "validity_from DATE NULL")
        if not has_col('students', 'validity_to'):
            add_col('students', "validity_to DATE NULL")
        if not has_col('students', 'reserved'):
            add_col('students', "reserved TINYINT(1) NOT NULL DEFAULT 0")
        if not has_col('students', 'is_disabled'):
            add_col('students', "is_disabled TINYINT(1) NOT NULL DEFAULT 0")
        if not has_col('students', 'branch_id'):
            add_col('students', "branch_id INT NULL")
            con.execute(text("UPDATE students SET branch_id = 1 WHERE branch_id IS NULL"))
        if not has_col('students', 'created_at'):
            add_col('students', "created_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP")

        # branches
        if not has_col('branches', 'seat_capacity'):
            add_col('branches', "seat_capacity INT NOT NULL DEFAULT 50")

        # shifts
        if not has_col('shifts', 'branch_id'):
            add_col('shifts', "branch_id INT NULL")
            con.execute(text("UPDATE shifts SET branch_id = 1 WHERE branch_id IS NULL"))

        # ---- MIGRATION: change UNIQUE(name) -> UNIQUE(branch_id, name)
        # drop any unique index that involves shifts.name alone
        idx_rows = con.execute(text("""
            SELECT DISTINCT INDEX_NAME
              FROM information_schema.statistics
             WHERE table_schema = DATABASE()
               AND table_name = 'shifts'
               AND column_name = 'name'
               AND NON_UNIQUE = 0
        """)).fetchall()
        for (idx_name,) in idx_rows:
            # avoid dropping our new composite if it already exists
            if idx_name != 'uq_shifts_branch_name':
                con.execute(text(f"DROP INDEX `{idx_name}` ON shifts"))

        # add composite unique if missing
        composite_exists = con.execute(text("""
            SELECT COUNT(*) FROM information_schema.statistics
             WHERE table_schema = DATABASE()
               AND table_name = 'shifts'
               AND INDEX_NAME = 'uq_shifts_branch_name'
        """)).scalar()
        if not composite_exists:
            con.execute(text("CREATE UNIQUE INDEX uq_shifts_branch_name ON shifts (branch_id, name)"))

        # attendance table
        con.execute(text("""
            CREATE TABLE IF NOT EXISTS attendance (
                id INT AUTO_INCREMENT PRIMARY KEY,
                student_id INT NOT NULL,
                att_date DATE NOT NULL,
                present TINYINT(1) NOT NULL DEFAULT 1,
                shift_id INT NULL,
                UNIQUE KEY u_att (student_id, att_date, shift_id)
            )
        """))

        # default branding row
        con.execute(text("""
            INSERT INTO library_settings (id, brand_name)
            VALUES (1, 'Library')
            ON DUPLICATE KEY UPDATE brand_name = VALUES(brand_name)
        """))

        # make sure at least one branch exists
        cnt_br = con.execute(text("SELECT COUNT(*) FROM branches")).scalar() or 0
        if cnt_br == 0:
            con.execute(text("INSERT INTO branches (name, seat_capacity) VALUES ('Main Library', 50)"))

def seed_defaults():
    """Seed 4 default shifts for branch 1 only if that branch currently has none."""
    from datetime import time as _t
    # find main branch id
    bid = db.session.execute(text("""
        SELECT id FROM branches ORDER BY id LIMIT 1
    """)).scalar()
    if not bid:
        return
    has = db.session.execute(text("SELECT COUNT(*) FROM shifts WHERE branch_id=:b"), {"b": bid}).scalar()
    if has and has > 0:
        return
    db.session.add_all([
        Shift(name="Morning",   start_time=_t(6,0),  end_time=_t(12,0), fee=800,  branch_id=bid),
        Shift(name="Afternoon", start_time=_t(12,0), end_time=_t(17,0), fee=900,  branch_id=bid),
        Shift(name="Evening",   start_time=_t(17,0), end_time=_t(22,0), fee=1000, branch_id=bid),
        Shift(name="Night",     start_time=_t(22,0), end_time=_t(6,0),  fee=700,  branch_id=bid),
    ])
    db.session.commit()
