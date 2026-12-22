"""Small SQLite memory so the radar knows what it showed before and which keywords are growing."""
import sqlite3
from datetime import date
from pathlib import Path

from .models import Post

SCHEMA = """
create table if not exists featured(platform text, post_id text, week text, primary key(platform, post_id));
create table if not exists pk_update(key text primary key, week text);
create table if not exists keyword_week(keyword text, week text, engagement real, primary key(keyword, week));
"""


class History:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.executescript(SCHEMA)
        self.week = date.today().strftime("%G-W%V")

    def already_featured(self, p: Post) -> bool:
        row = self.db.execute("select week from featured where platform=? and post_id=?", (p.platform, p.post_id)).fetchone()
        return bool(row and row[0] != self.week)

    def last_week_keywords(self) -> dict[str, float]:
        row = self.db.execute("select max(week) from keyword_week where week < ?", (self.week,)).fetchone()
        if not row or not row[0]:
            return {}
        return dict(self.db.execute("select keyword, engagement from keyword_week where week=?", (row[0],)))

    def seen_update(self, key: str) -> bool:
        row = self.db.execute("select week from pk_update where key=?", (key,)).fetchone()
        return bool(row and row[0] != self.week)

    def save_updates(self, updates: list[dict]):
        self.db.executemany("insert or ignore into pk_update values (?,?)", [(u["key"], self.week) for u in updates])
        self.db.commit()

    def save(self, featured: list[Post], keywords: list[dict]):
        self.db.executemany("insert or ignore into featured values (?,?,?)",
                            [(p.platform, p.post_id, self.week) for p in featured])
        self.db.executemany("insert or replace into keyword_week values (?,?,?)",
                            [(k["keyword"], self.week, k["engagement"]) for k in keywords])
        self.db.commit()
