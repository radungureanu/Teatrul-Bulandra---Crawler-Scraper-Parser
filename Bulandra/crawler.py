from collections import Counter
import hashlib
import logging
import sqlite3
import sys
import tempfile
from pathlib import Path
from urllib.error import URLError

from database import DATA, connect, initialize, now
from network import Client
from parsing import LIST, PROGRAM, catalog, detail, schedule

LOG = logging.getLogger("bulandra")


def save_poster(raw, folder):
    if raw.startswith(b"\xff\xd8\xff"):
        ext = "jpg"
    elif raw.startswith(b"\x89PNG\r\n\x1a\n"):
        ext = "png"
    elif raw.startswith(b"RIFF") and raw[8:12] == b"WEBP":
        ext = "webp"
    elif raw.startswith((b"GIF87a", b"GIF89a")):
        ext = "gif"
    else:
        raise ValueError("Format de imagine nerecunoscut")
    digest = hashlib.sha256(raw).hexdigest()
    filename = digest + "." + ext
    folder.mkdir(exist_ok=True, parents=True)
    target = folder / filename
    if not target.exists():
        with tempfile.NamedTemporaryFile(dir=folder, delete=False) as f:
            f.write(raw)
        Path(f.name).replace(target)
    return filename, digest


def write_snapshot(db, shows, events, stamp):
    """Toată ediția devine vizibilă într-o singură tranzacție."""
    with db:
        db.execute("UPDATE shows SET active=0")
        ids = {}
        for show in shows:
            fields = list(show)
            updates = ", ".join(f"{f}=excluded.{f}" for f in fields if f != "source_url")
            sql = (f"INSERT INTO shows ({', '.join(fields)}, active, last_seen_at) "
                   f"VALUES ({', '.join('?' for _ in fields)}, 1, ?) "
                   f"ON CONFLICT(source_url) DO UPDATE SET {updates}, active=1, last_seen_at=excluded.last_seen_at")
            db.execute(sql, [show[f] for f in fields] + [stamp])
            url = show["source_url"]
            ids[url] = db.execute("SELECT id FROM shows WHERE source_url=?", (url,)).fetchone()[0]
        # ID-urile văzute disting două importuri încheiate în aceeași secundă.
        db.execute("CREATE TEMP TABLE IF NOT EXISTS seen(id INTEGER PRIMARY KEY)")
        db.execute("DELETE FROM seen")
        url_counts = Counter(e["source_url"] for e in events)
        for e in events:
            sid = ids[e["show_url"]]
            slot = db.execute("""SELECT id FROM performances
                    WHERE show_id=? AND start_at=? AND venue IS ?""",
                    (sid, e["start_at"], e["venue"])).fetchone()
            original = db.execute("""SELECT id FROM performances WHERE source_url=? AND show_id=?""",
                                  (e["source_url"], sid)).fetchone() if e["source_url"] and url_counts[e["source_url"]] == 1 else None
            if original and slot and original[0] != slot[0]:
                db.execute("DELETE FROM performances WHERE id=?", (original[0],))
            found = slot or original
            values = (sid, e["start_at"], e["end_at"], e["venue"], e["source_url"],
                      e["performance_type"], e["status"], stamp)
            if found:
                db.execute("""UPDATE performances SET show_id=?,start_at=?,end_at=?,venue=?,source_url=?,
                           performance_type=?,status=?,last_seen_at=? WHERE id=?""", values + (found[0],))
                pid = found[0]
            else:
                pid = db.execute("""INSERT INTO performances(show_id,start_at,end_at,venue,source_url,
                                performance_type,status,last_seen_at) VALUES(?,?,?,?,?,?,?,?)""",values).lastrowid
            db.execute("INSERT OR IGNORE INTO seen VALUES(?)",(pid,))
        db.execute("DELETE FROM performances WHERE start_at>=? AND id NOT IN (SELECT id FROM seen)", (stamp,))


def sync(fetch, folder=DATA, stamp=None):
    catalog_items = catalog(fetch(LIST))
    events = schedule(fetch(PROGRAM), catalog_items)
    shows = []
    for pos, (url, item) in enumerate(catalog_items.items(), 1):
        LOG.info("[%d/%d] %s", pos,len(catalog_items),item["title"])
        try:
            row = detail(fetch(url), item)
        except (ValueError, OSError) as exc:
            raise ValueError(f"{url} — {exc}") from exc
        image = row.get("poster_source_url")
        if image:
            try:
                row["poster_path"], row["poster_hash"] = save_poster(fetch(image), folder / "posters")
            except (OSError, ValueError) as exc:
                LOG.warning("Afiș indisponibil pentru %s (%s).", row["title"], exc)
                # Omiterea coloanelor de afiș păstrează imaginea descărcată anterior.
                row.pop("poster_source_url", None)
        else:
            row.update(poster_path=None,poster_hash=None)
        shows.append(row)
    db = connect(folder)
    try:
        initialize(db)
        write_snapshot(db, shows, events, stamp or now())
    finally:
        db.close()
    return len(shows), len(events)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO,format="%(levelname)s · %(message)s")
    try:
        n, m = sync(Client().fetch)
        print(f"Import încheiat. {n} fișe și {m} apariții în programul sursă.")
    except (ValueError, KeyError, TypeError, URLError, OSError, sqlite3.Error) as exc:
        print(f"Import întrerupt. Ediția precedentă rămâne disponibilă. {exc}",file=sys.stderr)
        sys.exit(1)
