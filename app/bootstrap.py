# app/bootstrap.py
from flask import session, g, flash, redirect, url_for, request
from app.extensions import db
from app.models import Branch, LibrarySettings

DEFAULT_SEAT_CAPACITY = 50

def get_current_branch():
    """Read the selected branch from session; create/select a default if needed."""
    bid = session.get("branch_id")
    b = Branch.query.get(bid) if bid else Branch.query.order_by(Branch.id).first()
    if not b:
        # ensure a default branch exists
        try:
            b = Branch(name="Main Library", seat_capacity=DEFAULT_SEAT_CAPACITY)
        except TypeError:
            # if your Branch model doesn't have seat_capacity column yet
            b = Branch(name="Main Library")
        db.session.add(b)
        db.session.commit()
    session["branch_id"] = b.id
    g.current_branch = b
    return b

def register_common(app):
    """Register common hooks & helpers (branch loader, context vars, branch switch route)."""

    @app.before_request
    def _load_branch():
        # Make current branch available as g.current_branch
        get_current_branch()

    @app.context_processor
    def inject_common():
        """Variables available in ALL templates (used by base.html)."""
        lib = LibrarySettings.query.get(1)
        return {
            "lib": lib,  # branding/settings (base.html uses this)
            "current_branch": getattr(g, "current_branch", None),
            "all_branches": Branch.query.order_by(Branch.name).all(),
        }

    # Simple route to switch the active branch from the UI
    @app.get("/set-branch/<int:bid>")
    def set_branch(bid):
        b = Branch.query.get_or_404(bid)
        session["branch_id"] = b.id
        g.current_branch = b
        flash(f"Switched to {b.name}", "success")
        # return to previous page or dashboard
        return redirect(request.referrer or url_for("main.dashboard"))
