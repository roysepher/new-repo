from flask import Blueprint
from sqlalchemy.exc import IntegrityError

from ..errors import APIError, ValidationError
from ..extensions import db
from ..models import User
from ..security import authenticate, create_access_token, hash_password
from ..validation import check_email, check_password, check_username, get_json_object

bp = Blueprint("auth", __name__, url_prefix="/auth")


def _username_taken(username):
    return APIError(409, "username_taken", f"The username '{username}' is already taken.")


def _email_taken():
    return APIError(409, "email_taken", "An account with that email already exists.")


@bp.post("/register")
def register():
    data = get_json_object()
    username, username_error = check_username(data.get("username"))
    email, email_error = check_email(data.get("email"))
    password, password_error = check_password(data.get("password"))
    errors = {
        "username": username_error,
        "email": email_error,
        "password": password_error,
    }
    errors = {field: message for field, message in errors.items() if message}
    if errors:
        raise ValidationError(errors)

    if db.session.execute(db.select(User.id).filter_by(username=username)).first():
        raise _username_taken(username)
    if db.session.execute(db.select(User.id).filter_by(email=email)).first():
        raise _email_taken()

    user = User(username=username, email=email, password_hash=hash_password(password))
    db.session.add(user)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        if db.session.execute(db.select(User.id).filter_by(username=username)).first():
            raise _username_taken(username)
        if db.session.execute(db.select(User.id).filter_by(email=email)).first():
            raise _email_taken()
        raise
    return {"id": user.id, "username": user.username, "email": user.email}, 201


@bp.post("/login")
def login():
    data = get_json_object()
    is_legacy_username_login = "email" not in data and "username" in data
    identifier, identifier_error = (
        check_username(data.get("username"))
        if is_legacy_username_login
        else check_email(data.get("email"))
    )
    password = data.get("password")
    errors = {"username" if is_legacy_username_login else "email": identifier_error}
    if not isinstance(password, str) or not password:
        errors["password"] = "is required"
    errors = {field: message for field, message in errors.items() if message}
    if errors:
        raise ValidationError(errors)

    user = authenticate(identifier, password, by_username=is_legacy_username_login)
    if user is None:
        raise APIError(401, "invalid_credentials", "Incorrect email or password.")

    token, expires_in = create_access_token(user)
    return {"access_token": token, "token_type": "Bearer", "expires_in": expires_in}
