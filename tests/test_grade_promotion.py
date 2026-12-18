import sqlite3
from datetime import datetime

import pytest

from src.services import grade_promotion as gp
from src.services.grade_promotion import SGT, next_grade, promote_if_new_year


@pytest.fixture
def db(tmp_path):
    gp.reset_for_tests()
    path = tmp_path / "db.sqlite3"
    with sqlite3.connect(path) as c:
        c.execute("CREATE TABLE user (id INTEGER PRIMARY KEY, name TEXT, grade TEXT)")
        c.execute("CREATE TABLE usersetting (id INTEGER PRIMARY KEY, user_id INT, moe_grade TEXT)")
        c.executemany(
            "INSERT INTO user (name, grade) VALUES (?, ?)",
            [("A", "P1"), ("B", "P5"), ("C", "P6"), ("D", ""), ("E", None), ("F", "p3"), ("G", "S1")],
        )
        c.executemany(
            "INSERT INTO usersetting (user_id, moe_grade) VALUES (?, ?)",
            [(1, "P1"), (2, None), (3, "P6")],
        )
    yield path
    gp.reset_for_tests()


def grades(path):
    with sqlite3.connect(path) as c:
        users = [r[0] for r in c.execute("SELECT grade FROM user ORDER BY id")]
        settings = [r[0] for r in c.execute("SELECT moe_grade FROM usersetting ORDER BY id")]
    return users, settings


def at(y, m, d, h=0, minute=0):
    return datetime(y, m, d, h, minute, tzinfo=SGT)


def test_next_grade():
    assert next_grade("P1") == "P2"
    assert next_grade("P5") == "P6"
    assert next_grade("P6") == "P6"
    assert next_grade("p2") == "P3"
    assert next_grade("P2", years=3) == "P5"
    assert next_grade("P4", years=5) == "P6"
    for g in ("", None, "S1", "K2", "P0", "P7"):
        assert next_grade(g) == g


def test_nothing_happens_during_2026(db):
    assert promote_if_new_year(db, now=at(2026, 12, 31, 23, 59)) == 0
    assert grades(db) == (["P1", "P5", "P6", "", None, "p3", "S1"], ["P1", None, "P6"])


def test_promotes_everyone_on_1_jan_singapore_time(db):
    assert promote_if_new_year(db, now=at(2027, 1, 1, 0, 1)) == 4
    assert grades(db) == (["P2", "P6", "P6", "", None, "P4", "S1"], ["P2", None, "P6"])


def test_uses_singapore_time_not_utc(db):
    # 31 Dec 17:00 UTC is already 1 Jan 01:00 in Singapore.
    from datetime import timezone
    now = datetime(2026, 12, 31, 17, 0, tzinfo=timezone.utc)
    assert promote_if_new_year(db, now=now) == 4


def test_only_once_per_year_even_after_restart(db):
    promote_if_new_year(db, now=at(2027, 1, 1))
    gp.reset_for_tests()  # simulate a server restart
    assert promote_if_new_year(db, now=at(2027, 6, 1)) == 0
    assert grades(db)[0][:2] == ["P2", "P6"]
    # ...and again the next year.
    assert promote_if_new_year(db, now=at(2028, 1, 1)) > 0
    assert grades(db)[0][:2] == ["P3", "P6"]


def test_missed_years_catch_up(db):
    promote_if_new_year(db, now=at(2029, 3, 1))
    assert grades(db)[0][:2] == ["P4", "P6"]
