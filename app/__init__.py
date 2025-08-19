from flask import Flask, session, g
from .extensions import db
from .models import Branch

def create_app():
    app = Flask(__name__, static_folder="../static", template_folder="../templates")

    # Config
    from config import Config
    app.config.from_object(Config)

    # Extensions
    db.init_app(app)

    # Global library (branch) context
    @app.before_request
    def _load_branch():
        bid = session.get("branch_id")
        b = Branch.query.get(bid) if bid else Branch.query.order_by(Branch.id).first()
        if not b:
            b = Branch(name="Main Library", seat_capacity=50)
            db.session.add(b)
            db.session.commit()
        session["branch_id"] = b.id
        g.current_branch = b

    @app.context_processor
    def inject_branches():
        return {
            "current_branch": getattr(g, "current_branch", None),
            "all_branches": Branch.query.order_by(Branch.name).all()
        }

    # Blueprints
    from .blueprints.main import bp as main_bp
    from .blueprints.students import bp as students_bp
    from .blueprints.payments import bp as payments_bp
    from .blueprints.settings import bp as settings_bp
    from .blueprints.dues import bp as dues_bp  
    
    app.register_blueprint(main_bp)
    app.register_blueprint(students_bp, url_prefix="/students")
    app.register_blueprint(payments_bp)
    app.register_blueprint(settings_bp)
    app.register_blueprint(dues_bp)

    return app
