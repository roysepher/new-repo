from flask import Blueprint, g

from ..errors import APIError
from ..extensions import db
from ..models import Habit
from ..security import auth_required
from ..validation import get_json_object, validate_habit

bp = Blueprint("habits", __name__, url_prefix="/api/habits")


def get_owned_habit(habit_id):
    habit = db.session.get(Habit, habit_id)
    if habit is None:
        raise APIError(404, "habit_not_found", f"Habit {habit_id} does not exist.")
    if habit.owner_id != g.current_user.id:
        raise APIError(403, "forbidden", "This habit belongs to another user.")
    return habit


@bp.post("")
@auth_required
def create_habit():
    values = validate_habit(get_json_object())
    habit = Habit(owner_id=g.current_user.id, **values)
    db.session.add(habit)
    db.session.commit()
    return habit.to_dict(), 201


@bp.get("/<int:habit_id>")
@auth_required
def get_habit(habit_id):
    return get_owned_habit(habit_id).to_dict()


@bp.patch("/<int:habit_id>")
@auth_required
def update_habit(habit_id):
    habit = get_owned_habit(habit_id)
    values = validate_habit(get_json_object(), partial=True)
    for name, value in values.items():
        setattr(habit, name, value)
    db.session.commit()
    return habit.to_dict()


@bp.delete("/<int:habit_id>")
@auth_required
def delete_habit(habit_id):
    habit = get_owned_habit(habit_id)
    db.session.delete(habit)
    db.session.commit()
    return "", 204
