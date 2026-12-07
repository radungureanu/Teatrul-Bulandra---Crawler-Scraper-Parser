import sqlite3
import unicodedata
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
ZONE = ZoneInfo("Europe/Bucharest")


def now():
    return datetime.now(ZONE).replace(tzinfo=None).isoformat(timespec="seconds")


def fold(text):
    return "".join(c for c in unicodedata.normalize("NFKD", text.casefold())
                   if not unicodedata.combining(c))


def connect(folder=DATA):
    folder.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(folder / "teatru.sqlite3", timeout=20)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.create_function("fold", 1, fold)
    return db


def initialize(db):
    db.executescript((ROOT / "schema.sql").read_text(encoding="utf-8"))
