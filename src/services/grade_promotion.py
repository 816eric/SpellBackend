"""Yearly school-level promotion.

The Singapore school year starts on 1 January, so on the first request (or
startup) in a new year every user moves up one primary level: P1 -> P2 ...
P5 -> P6. P6 stays P6 (the app only covers primary school). Both the
profile grade (`user.grade`, which filters lessons) and the word-cards
grade (`usersetting.moe_grade`) are promoted.

The year of the last promotion is stored in the `appmeta` table, so the
promotion runs exactly once per year even across restarts and Fly.io
machine stop/start cycles. If the server is down over New Year, the
promotion happens on the first start after, and a gap of several years
promotes several levels.
"""

import re
import sqlite3
from datetime import datetime, timedelta, timezone

SGT = timezone(timedelta(hours=8))
MAX_PRIMARY = 6
META_KEY = "grade_promotion_year"
# Grades in the database were set for this school year. Used when the
# marker doesn't exist yet, so deploying after 1 Jan still promotes.
BASELINE_YEAR = 2026

_GRADE_RE = re.compile(r"^\s*P(\d)\s*$", re.IGNORECASE)

# Year already handled by this process: skips the DB on every request.
_checked_year = None


def next_grade(grade, years=1):
    """`grade` moved up [years] primary levels, capped at P6. Anything that
    isn't a P1-P6 grade (empty, secondary, custom) is returned unchanged."""
    if not grade:
        return grade
    m = _GRADE_RE.match(grade)
    if not m:
        return grade
    level = int(m.group(1))
    if not 1 <= level <= MAX_PRIMARY:
        return grade
    return f"P{min(level + years, MAX_PRIMARY)}"


def _school_year(now=None):
    return (now or datetime.now(SGT)).astimezone(SGT).year


def promote_if_new_year(db_path, now=None):
    """Promote everyone if a new school year has started since the last
    promotion. Returns the number of grades changed (0 if nothing to do)."""
    global _checked_year
    year = _school_year(now)
    if _checked_year == year:
        return 0

    conn = sqlite3.connect(str(db_path), timeout=30, isolation_level=None)
    try:
        conn.execute("BEGIN IMMEDIATE")  # one promoter at a time
        conn.execute(
            "CREATE TABLE IF NOT EXISTS appmeta (key TEXT PRIMARY KEY, value TEXT)"
        )
        row = conn.execute(
            "SELECT value FROM appmeta WHERE key = ?", (META_KEY,)
        ).fetchone()
        last = int(row[0]) if row else BASELINE_YEAR
        changed = 0
        if year > last:
            years = year - last
            for table, column in (("user", "grade"), ("usersetting", "moe_grade")):
                exists = conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                    (table,),
                ).fetchone()
                if not exists:
                    continue
                for rid, grade in conn.execute(
                    f'SELECT id, "{column}" FROM "{table}"'
                ).fetchall():
                    new = next_grade(grade, years)
                    if new != grade:
                        conn.execute(
                            f'UPDATE "{table}" SET "{column}" = ? WHERE id = ?',
                            (new, rid),
                        )
                        changed += 1
        conn.execute(
            "INSERT INTO appmeta (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (META_KEY, str(max(year, last))),
        )
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()

    _checked_year = year
    if changed:
        print(f"School year {year}: promoted {changed} grade(s)")
    return changed


def reset_for_tests():
    global _checked_year
    _checked_year = None
