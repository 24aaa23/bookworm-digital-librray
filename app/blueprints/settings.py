from flask import Blueprint, render_template, request, redirect, url_for, flash, session, g
from ..extensions import db
from ..models import Branch, Shift, LibrarySettings

bp = Blueprint("settings", __name__)

@bp.route('/settings', methods=['GET','POST'])
def settings_view():
    if request.method == 'POST':
        form = request.form.get('form')

        if form == 'branch_add':
            name = request.form.get('name') or 'New Library'
            seat_capacity = request.form.get('seat_capacity', type=int) or 50
            address = request.form.get('address')
            phone = request.form.get('phone')
            b = Branch(name=name, seat_capacity=seat_capacity, address=address, phone=phone)
            db.session.add(b); db.session.commit()
            session['branch_id'] = b.id
            flash('Library created & selected', 'success')

        elif form == 'branch_update':
            b = Branch.query.get_or_404(g.current_branch.id)
            b.name = request.form.get('name') or b.name
            b.address = request.form.get('address')
            b.phone = request.form.get('phone')
            b.seat_capacity = request.form.get('seat_capacity', type=int) or (b.seat_capacity or 50)
            db.session.commit()
            flash('Library updated', 'success')

        elif form == 'shift_add':
            from datetime import datetime as dt
            st = dt.strptime(request.form.get('start_time'), '%H:%M').time()
            et = dt.strptime(request.form.get('end_time'), '%H:%M').time()
            db.session.add(Shift(
                name=request.form.get('name'),
                start_time=st, end_time=et,
                fee=int(request.form.get('fee') or 0),
                branch_id=g.current_branch.id
            ))
            db.session.commit()
            flash('Shift added', 'success')

        elif form == 'shift_delete':
            sid = request.form.get('shift_id', type=int)
            Shift.query.filter_by(id=sid, branch_id=g.current_branch.id).delete()
            db.session.commit()
            flash('Shift deleted', 'success')

        elif form == 'library':
            lib = LibrarySettings.query.get(1) or LibrarySettings(id=1)
            lib.brand_name = request.form.get('brand_name')
            lib.logo_url = request.form.get('logo_url')
            lib.receipt_footer = request.form.get('receipt_footer')
            lib.contact_phone = request.form.get('contact_phone')
            db.session.add(lib); db.session.commit()
            flash('Branding saved', 'success')

        return redirect(url_for('settings.settings_view'))

    lib = LibrarySettings.query.get(1) or LibrarySettings(id=1, brand_name='Library')
    current = g.current_branch
    branches = Branch.query.order_by(Branch.name).all()
    shifts = Shift.query.filter_by(branch_id=current.id).order_by(Shift.start_time).all()
    return render_template('settings.html', lib=lib, current=current, branches=branches, shifts=shifts)

@bp.get("/set-branch/<int:bid>")
def set_branch(bid):
    b = Branch.query.get_or_404(bid)
    session["branch_id"] = b.id
    flash(f"Switched to {b.name}", "success")
    return redirect(request.referrer or url_for("main.dashboard"))
