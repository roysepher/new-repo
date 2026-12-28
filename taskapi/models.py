from datetime import date, datetime, timezone

from .extensions import db


def utcnow():
    """The current time in UTC, stored without a timezone (same on SQLite and Postgres)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def iso_utc(value):
    """2026-09-29 22:15:03 -> "2026-09-29T22:15:03Z"."""
    return value.strftime("%Y-%m-%dT%H:%M:%SZ") if value else None


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(30), unique=True, nullable=False)
    email = db.Column(db.String(254), nullable=True)
    password_hash = db.Column(db.String(256), nullable=False)
    display_name = db.Column(db.String(60))
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    __table_args__ = (db.Index("uq_users_email", "email", unique=True),)

    tasks = db.relationship("Task", back_populates="owner", cascade="all, delete-orphan")
    habits = db.relationship("Habit", back_populates="owner", cascade="all, delete-orphan")

    def to_dict(self):
        return {
            "id": self.id,
            "username": self.username,
            "email": self.email,
            "display_name": self.display_name,
        }


class Task(db.Model):
    __tablename__ = "tasks"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(120), nullable=False)
    description = db.Column(db.String(1000))
    done = db.Column(db.Boolean, nullable=False, default=False)
    due_date = db.Column(db.Date)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    owner_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)

    owner = db.relationship("User", back_populates="tasks")

    def to_dict(self):
        return {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "done": self.done,
            "due_date": self.due_date.isoformat() if self.due_date else None,
            "created_at": iso_utc(self.created_at),
            "owner_id": self.owner_id,
        }


class Habit(db.Model):
    __tablename__ = "habits"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(120), nullable=False)
    description = db.Column(db.String(1000))
    intervals = db.Column(db.String(20), nullable=False, default="daily")
    icon = db.Column(db.String(32), nullable=False, default="run")
    tracking_since = db.Column(db.Date, nullable=False, default=date.today)
    owner_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)

    owner = db.relationship("User", back_populates="habits")

    def to_dict(self):
        return {
            "id": self.id,
            "title": self.title,
            "trackingSince": self.tracking_since.isoformat(),
            "description": self.description,
            "intervals": self.intervals,
            "icon": self.icon,
        }
