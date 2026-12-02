"""Things the app writes: access log, case notes and the watchlist (one SQLite file).

The file is `app_data.db` next to app.py (set CNA_DB to use another). It holds who opened
what, so keep it out of git. There is no real login yet: the officer name comes from the
browser and is only as trustworthy as the person typing it.
"""

import sqlite3
from datetime import datetime, timezone
from os import getenv
from pathlib import Path

from .store import ROOT

SCHEMA = """
CREATE TABLE IF NOT EXISTS access_log (
  id INTEGER PRIMARY KEY, at TEXT NOT NULL, officer TEXT NOT NULL, action TEXT NOT NULL,
  target TEXT, detail TEXT, address TEXT);
CREATE TABLE IF NOT EXISTS notes (
  id INTEGER PRIMARY KEY, case_id TEXT NOT NULL, at TEXT NOT NULL, officer TEXT NOT NULL, text TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS watchlist (
  id INTEGER PRIMARY KEY, person_id TEXT NOT NULL UNIQUE, added_as TEXT NOT NULL, reason TEXT,
  since TEXT NOT NULL, added_at TEXT NOT NULL, officer TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS notes_case ON notes(case_id);
CREATE INDEX IF NOT EXISTS log_at ON access_log(at);
"""
MAX_NOTE = 2000


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def db_path():
    return Path(getenv("CNA_DB") or ROOT / "app_data.db")


def connect():
    con = sqlite3.connect(db_path())
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con


def clean_officer(name):
    name = " ".join(str(name or "").split())[:60]
    return name or "unknown"


# ---------- access log ----------
def log(officer, action, target=None, detail=None, address=None):
    with connect() as con:
        con.execute("INSERT INTO access_log (at, officer, action, target, detail, address) VALUES (?,?,?,?,?,?)",
                    (now(), clean_officer(officer), action, target, (detail or "")[:300] or None, address))


def read_log(officer=None, action=None, target=None, limit=500):
    sql, args = "SELECT * FROM access_log WHERE 1=1", []
    for col, val in (("officer", officer), ("action", action), ("target", target)):
        if val:
            sql += f" AND {col} = ?"
            args.append(val)
    sql += " ORDER BY id DESC LIMIT ?"
    args.append(min(int(limit), 5000))
    with connect() as con:
        rows = [dict(r) for r in con.execute(sql, args)]
        summary = {
            "officers": [r[0] for r in con.execute("SELECT DISTINCT officer FROM access_log ORDER BY officer")],
            "actions": [r[0] for r in con.execute("SELECT DISTINCT action FROM access_log ORDER BY action")],
            "total": con.execute("SELECT count(*) FROM access_log").fetchone()[0],
        }
    return {"entries": rows, **summary}


# ---------- case notes ----------
def add_note(case_id, officer, text):
    text = str(text or "").strip()
    if not text:
        raise ValueError("Write something first")
    if len(text) > MAX_NOTE:
        raise ValueError(f"Notes are limited to {MAX_NOTE} characters")
    with connect() as con:
        cur = con.execute("INSERT INTO notes (case_id, at, officer, text) VALUES (?,?,?,?)",
                          (case_id, now(), clean_officer(officer), text))
        return dict(con.execute("SELECT * FROM notes WHERE id = ?", (cur.lastrowid,)).fetchone())


def notes_for(case_ids):
    if not case_ids:
        return []
    marks = ",".join("?" * len(case_ids))
    with connect() as con:
        return [dict(r) for r in con.execute(f"SELECT * FROM notes WHERE case_id IN ({marks}) ORDER BY id", list(case_ids))]


# ---------- watchlist ----------
def watch(person_id, added_as, reason, since, officer):
    with connect() as con:
        con.execute("""INSERT INTO watchlist (person_id, added_as, reason, since, added_at, officer)
                       VALUES (?,?,?,?,?,?)
                       ON CONFLICT(person_id) DO UPDATE SET reason = excluded.reason, since = excluded.since""",
                    (person_id, added_as, (reason or "")[:200], since, now(), clean_officer(officer)))


def unwatch(person_id):
    with connect() as con:
        return con.execute("DELETE FROM watchlist WHERE person_id = ?", (person_id,)).rowcount


def watched():
    with connect() as con:
        return [dict(r) for r in con.execute("SELECT * FROM watchlist ORDER BY added_at DESC")]
