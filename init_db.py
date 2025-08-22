# init_db.py — safe to run multiple times
try:
    # If your app exposes `app` directly
    from app import app, db
except Exception:
    # If your app uses an app factory
    from app import create_app, db  # type: ignore
    app = create_app()

# Import models you need to create/seed
from app.models import Branch  # adjust if your models are in a different module

with app.app_context():
    # Create all tables
    db.create_all()

    # Seed one Branch if none exists (your code expects a branch)
    if not Branch.query.first():
        b = Branch(name="Main Branch", address="N/A", phone="N/A", seat_capacity=50)
        db.session.add(b)
        db.session.commit()

print("DB initialized ✅")
