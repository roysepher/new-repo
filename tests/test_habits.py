from datetime import date

from taskapi.extensions import db
from taskapi.models import Habit
from conftest import assert_error


def add_habits(client, headers, count, prefix="Habit"):
    owner_id = client.get("/users/me", headers=headers).get_json()["id"]
    with client.application.app_context():
        habits = [
            Habit(
                owner_id=owner_id,
                title=f"{prefix} {index}",
                description=f"Description {index}",
                tracking_since=date(2026, 1, index),
            )
            for index in range(1, count + 1)
        ]
        db.session.add_all(habits)
        db.session.commit()
        return [habit.to_dict() for habit in habits]


def test_home_day_returns_owned_paginated_habits_and_calendar(client, signup):
    owner_headers = signup()
    owner_habits = add_habits(client, owner_headers, 3)
    add_habits(client, signup("bob", "bob-password-1"), 1, "Bob's habit")

    response = client.get(
        "/api/home/day?date=2026-01-01&page=2&per_page=2",
        headers=owner_headers,
    )

    assert response.status_code == 200
    body = response.get_json()
    assert body["selectedDate"] == "2026-01-01"
    assert body["user"]["username"] == "alice"
    assert body["stripDays"] == [
        {"date": "2025-12-30", "weekday": "Tue", "day": 30, "selected": False},
        {"date": "2025-12-31", "weekday": "Wed", "day": 31, "selected": False},
        {"date": "2026-01-01", "weekday": "Thu", "day": 1, "selected": True},
        {"date": "2026-01-02", "weekday": "Fri", "day": 2, "selected": False},
        {"date": "2026-01-03", "weekday": "Sat", "day": 3, "selected": False},
    ]
    assert (body["page"], body["per_page"], body["total"], body["pages"]) == (2, 2, 3, 2)
    assert body["habits"] == owner_habits[2:]


def test_home_day_requires_auth_and_valid_date(client, signup):
    assert_error(client.get("/api/home/day"), 401, "missing_token")

    headers = signup()
    error = assert_error(
        client.get("/api/home/day?date=not-a-date", headers=headers),
        400,
        "validation_error",
    )
    assert error["fields"] == {"date": "must be a real date in YYYY-MM-DD format"}

    error = assert_error(
        client.get("/api/home/day?page=0", headers=headers),
        400,
        "validation_error",
    )
    assert set(error["fields"]) == {"page"}


def test_home_day_empty_list_has_zero_pages(client, signup):
    body = client.get("/api/home/day?date=2026-01-01", headers=signup()).get_json()

    assert body["habits"] == []
    assert (body["page"], body["per_page"], body["total"], body["pages"]) == (1, 10, 0, 0)


def test_habit_detail_returns_owned_habit_and_hides_others(client, signup):
    owner_headers = signup()
    habit = add_habits(client, owner_headers, 1)[0]
    other_headers = signup("bob", "bob-password-1")

    response = client.get(f"/api/habits/{habit['id']}", headers=owner_headers)
    assert response.status_code == 200
    assert response.get_json() == habit

    assert_error(
        client.get(f"/api/habits/{habit['id']}", headers=other_headers),
        403,
        "forbidden",
    )
    assert_error(
        client.get("/api/habits/999", headers=owner_headers),
        404,
        "habit_not_found",
    )
    assert_error(client.get("/api/habits/1"), 401, "missing_token")


def test_create_habit_returns_persisted_habit_and_uses_authenticated_owner(client, signup):
    owner_headers = signup()
    other_headers = signup("bob", "bob-password-1")
    payload = {
        "title": "  Morning walk  ",
        "description": "",
        "intervals": "3x-week",
        "icon": "run",
        "trackingSince": "2026-12-26",
        "owner_id": 999,
    }

    response = client.post("/api/habits", json=payload, headers=owner_headers)

    assert response.status_code == 201
    created_habit = response.get_json()
    assert created_habit == {
        "id": created_habit["id"],
        "title": "Morning walk",
        "trackingSince": "2026-12-26",
        "description": None,
        "intervals": "3x-week",
        "icon": "run",
    }
    assert client.get(
        f"/api/habits/{created_habit['id']}", headers=owner_headers
    ).get_json() == created_habit
    assert_error(
        client.get(f"/api/habits/{created_habit['id']}", headers=other_headers),
        403,
        "forbidden",
    )


def test_create_habit_requires_auth_and_all_required_fields(client, signup):
    assert_error(client.post("/api/habits", json={}), 401, "missing_token")

    error = assert_error(
        client.post("/api/habits", json={}, headers=signup()),
        400,
        "validation_error",
    )
    assert error["fields"] == {
        "title": "is required",
        "intervals": "is required",
        "icon": "is required",
        "trackingSince": "is required",
    }


def test_create_habit_rejects_invalid_interval_icon_and_dates(client, signup):
    headers = signup()
    payload = {
        "title": "Test habit",
        "description": None,
        "intervals": "daily",
        "icon": "run",
        "trackingSince": "2026-12-26",
    }
    invalid_values = [
        (
            "intervals",
            "monthly",
            "must be one of: daily, weekdays, weekends, weekly, 3x-week",
        ),
        (
            "icon",
            "unknown",
            "must be one of: run, book, water, journal, meditation",
        ),
        (
            "trackingSince",
            "2026-02-30",
            "must be a real calendar date in YYYY-MM-DD format",
        ),
    ]

    for field, invalid_value, message in invalid_values:
        response = client.post(
            "/api/habits",
            json={**payload, field: invalid_value},
            headers=headers,
        )
        error = assert_error(response, 400, "validation_error")
        assert error["fields"] == {field: message}


def test_patch_habit_updates_only_supplied_fields(client, signup):
    headers = signup()
    habit = add_habits(client, headers, 1)[0]

    response = client.patch(
        f"/api/habits/{habit['id']}",
        json={
            "title": "Updated walk",
            "description": None,
            "trackingSince": "2026-02-03",
        },
        headers=headers,
    )

    assert response.status_code == 200
    assert response.get_json() == {
        **habit,
        "title": "Updated walk",
        "description": None,
        "trackingSince": "2026-02-03",
    }
    assert client.get(
        f"/api/habits/{habit['id']}", headers=headers
    ).get_json() == response.get_json()


def test_patch_habit_requires_auth_and_at_least_one_field(client, signup):
    assert_error(client.patch("/api/habits/1", json={"title": "Updated"}), 401, "missing_token")

    headers = signup()
    add_habits(client, headers, 1)
    error = assert_error(
        client.patch("/api/habits/1", json={}, headers=headers),
        400,
        "validation_error",
    )
    assert error["message"] == (
        "Send at least one of: title, description, intervals, icon, trackingSince."
    )


def test_patch_habit_validates_fields_and_enforces_ownership(client, signup):
    owner_headers = signup()
    other_headers = signup("bob", "bob-password-1")
    habit = add_habits(client, owner_headers, 1)[0]

    assert_error(
        client.patch(
            f"/api/habits/{habit['id']}",
            json={"intervals": "monthly"},
            headers=owner_headers,
        ),
        400,
        "validation_error",
    )
    assert_error(
        client.patch(
            f"/api/habits/{habit['id']}",
            json={"title": "Not yours"},
            headers=other_headers,
        ),
        403,
        "forbidden",
    )
    assert_error(
        client.patch("/api/habits/999", json={"title": "Missing"}, headers=owner_headers),
        404,
        "habit_not_found",
    )


def test_delete_habit_requires_auth_and_deletes_owned_habit(client, signup):
    owner_headers = signup()
    other_headers = signup("bob", "bob-password-1")
    habit = add_habits(client, owner_headers, 1)[0]
    path = f"/api/habits/{habit['id']}"

    assert_error(client.delete(path), 401, "missing_token")
    assert_error(client.delete(path, headers=other_headers), 403, "forbidden")

    response = client.delete(path, headers=owner_headers)

    assert response.status_code == 204
    assert response.data == b""
    assert_error(client.get(path, headers=owner_headers), 404, "habit_not_found")
    assert_error(client.delete(path, headers=owner_headers), 404, "habit_not_found")
