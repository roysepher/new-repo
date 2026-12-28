import sqlite3

import pytest
from sqlalchemy import inspect

from taskapi import create_app
from taskapi.config import (
    DevelopmentConfig,
    ProductionConfig,
    normalize_database_url,
    parse_origins,
)
from taskapi.extensions import db
from taskapi.models import Habit, Task, User


def count(model):
    return db.session.scalar(db.select(db.func.count()).select_from(model))


def test_init_db_command(app):
    result = app.test_cli_runner().invoke(args=["init-db"])
    assert result.exit_code == 0, result.output
    assert "ready" in result.output


def test_seed_is_idempotent_and_gives_three_pages(app, client):
    runner = app.test_cli_runner()
    first = runner.invoke(args=["seed"])
    assert first.exit_code == 0, first.output
    assert "demo: created" in first.output and "other: created" in first.output
    second = runner.invoke(args=["seed"])
    assert second.exit_code == 0, second.output
    assert "already exists" in second.output
    assert count(User) == 2 and count(Task) == 28 and count(Habit) == 15

    token = client.post("/auth/login", json={"email": "demo@example.test", "password": "demo-password-1"}
                        ).get_json()["access_token"]
    headers = {"Authorization": "Bearer " + token}
    page1 = client.get("/tasks?page=1&per_page=10", headers=headers).get_json()
    page3 = client.get("/tasks?page=3&per_page=10", headers=headers).get_json()
    assert (page1["total"], page1["pages"], len(page1["items"])) == (25, 3, 10)
    assert len(page3["items"]) == 5
    assert any(t["done"] for t in page1["items"]) and not all(t["done"] for t in page1["items"])
    assert any(t["due_date"] for t in page1["items"])
    habit_page = client.get(
        "/api/home/day?date=2026-12-24&page=2",
        headers=headers,
    ).get_json()
    assert (habit_page["total"], habit_page["pages"], len(habit_page["habits"])) == (12, 2, 2)

    # demo gets 403 on other's tasks
    other = client.post("/auth/login", json={"email": "other@example.test", "password": "other-password-1"})
    other_headers = {"Authorization": "Bearer " + other.get_json()["access_token"]}
    other_task_id = client.get("/tasks", headers=other_headers).get_json()["items"][0]["id"]
    assert client.get(f"/tasks/{other_task_id}", headers=headers).status_code == 403


def test_seed_reset_restores_the_demo_data(app, client):
    runner = app.test_cli_runner()
    runner.invoke(args=["seed"])
    demo = db.session.execute(db.select(User).filter_by(username="demo")).scalar_one()
    db.session.delete(demo.tasks[0])
    db.session.commit()
    assert count(Task) == 27
    result = runner.invoke(args=["seed", "--reset"])
    assert result.exit_code == 0, result.output
    assert count(User) == 2 and count(Task) == 28 and count(Habit) == 15


def test_seed_fills_emails_for_existing_demo_users(app):
    runner = app.test_cli_runner()
    assert runner.invoke(args=["seed"]).exit_code == 0
    for user in db.session.scalars(db.select(User)):
        user.email = None
    db.session.commit()

    result = runner.invoke(args=["seed"])
    assert result.exit_code == 0, result.output
    demo = db.session.execute(db.select(User).filter_by(username="demo")).scalar_one()
    other = db.session.execute(db.select(User).filter_by(username="other")).scalar_one()
    assert demo.email == "demo@example.test"
    assert other.email == "other@example.test"


def test_startup_adds_email_column_to_existing_database(tmp_path, monkeypatch):
    database_path = tmp_path / "legacy.db"
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            "CREATE TABLE users ("
            "id INTEGER PRIMARY KEY, username VARCHAR(30) NOT NULL UNIQUE, "
            "password_hash VARCHAR(256) NOT NULL, display_name VARCHAR(60), "
            "created_at DATETIME NOT NULL)"
        )
        connection.execute(
            "INSERT INTO users (username, password_hash, created_at) "
            "VALUES ('legacy', 'hash', CURRENT_TIMESTAMP)"
        )

    monkeypatch.setattr(DevelopmentConfig, "SQLALCHEMY_DATABASE_URI", f"sqlite:///{database_path}")
    app = create_app("development")
    with app.app_context():
        columns = {column["name"] for column in inspect(db.engine).get_columns("users")}
        indexes = {index["name"] for index in inspect(db.engine).get_indexes("users")}
    assert "email" in columns
    assert "uq_users_email" in indexes


def test_parse_origins():
    assert parse_origins(" http://localhost:5173/ , https://my-app.onrender.com,, ") == [
        "http://localhost:5173", "https://my-app.onrender.com"]


@pytest.mark.parametrize("url, expected", [
    ("postgres://u:p@host:5432/db", "postgresql+psycopg://u:p@host:5432/db"),
    ("postgresql://u:p@host/db?sslmode=require", "postgresql+psycopg://u:p@host/db?sslmode=require"),
    ("postgresql+psycopg://u:p@db:5432/db", "postgresql+psycopg://u:p@db:5432/db"),
    ("sqlite:///taskapi.db", "sqlite:///taskapi.db"),
    (None, None),
])
def test_normalize_database_url(url, expected):
    assert normalize_database_url(url) == expected


def test_production_refuses_to_start_without_secrets(monkeypatch):
    monkeypatch.setattr(ProductionConfig, "SQLALCHEMY_DATABASE_URI", None)
    monkeypatch.setattr(ProductionConfig, "JWT_SECRET", None)
    with pytest.raises(RuntimeError, match="DATABASE_URL, JWT_SECRET"):
        create_app("production")


def test_unknown_config_name():
    with pytest.raises(RuntimeError, match="Unknown config"):
        create_app("staging")
