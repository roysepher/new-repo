from datetime import date, timedelta

from flask import Blueprint, g, request

from ..errors import ValidationError
from ..extensions import db
from ..models import Habit
from ..security import auth_required
from ..validation import query_int

bp = Blueprint("home", __name__, url_prefix="/api/home")
MAX_PER_PAGE = 50


@bp.get("/day")
@auth_required
def get_day():
    raw_date = request.args.get("date")
    if raw_date is None:
        selected_date = date.today()
    else:
        try:
            selected_date = date.fromisoformat(raw_date)
        except ValueError:
            raise ValidationError({"date": "must be a real date in YYYY-MM-DD format"})
        if selected_date.isoformat() != raw_date:
            raise ValidationError({"date": "must be a real date in YYYY-MM-DD format"})

    page, page_error = query_int("page", default=1)
    per_page, per_page_error = query_int(
        "per_page", default=10, maximum=MAX_PER_PAGE
    )
    errors = {
        field: message
        for field, message in {"page": page_error, "per_page": per_page_error}.items()
        if message
    }
    if errors:
        raise ValidationError(errors, "Invalid pagination parameters. See 'fields' for details.")

    owned_habits = Habit.owner_id == g.current_user.id
    total = db.session.scalar(
        db.select(db.func.count()).select_from(Habit).where(owned_habits)
    )
    pages = (total + per_page - 1) // per_page
    habits = []
    if page <= pages:
        query = (
            db.select(Habit)
            .where(owned_habits)
            .order_by(Habit.id)
            .limit(per_page)
            .offset((page - 1) * per_page)
        )
        habits = db.session.scalars(query).all()

    strip_days = []
    for offset in range(-2, 3):
        day = selected_date + timedelta(days=offset)
        strip_days.append({
            "date": day.isoformat(),
            "weekday": day.strftime("%a"),
            "day": day.day,
            "selected": day == selected_date,
        })

    return {
        "selectedDate": selected_date.isoformat(),
        "user": g.current_user.to_dict(),
        "stripDays": strip_days,
        "habits": [habit.to_dict() for habit in habits],
        "page": page,
        "per_page": per_page,
        "total": total,
        "pages": pages,
    }
