import json
from flask import Flask, abort, g, render_template, request, send_from_directory
from database import DATA, connect, initialize, now

MONTHS = "ianuarie februarie martie aprilie mai iunie iulie august septembrie octombrie noiembrie decembrie".split()
DAYS = "luni marți miercuri joi vineri sâmbătă duminică".split()
from datetime import datetime


def create_app(folder=DATA):
    app = Flask(__name__)
    fresh = connect(folder)
    initialize(fresh)
    fresh.close()

    def db():
        if "db" not in g:
            g.db = connect(folder)
        return g.db

    @app.teardown_appcontext
    def close_db(error):
        if "db" in g:
            g.db.close()

    @app.template_filter("date_ro")
    def date_ro(value, mode="full"):
        d = datetime.fromisoformat(value)
        if mode == "month":
            return f"{MONTHS[d.month-1]} {d.year}"
        if mode == "short":
            return f"{d.day} {MONTHS[d.month-1]}"
        return f"{DAYS[d.weekday()]}, {d.day} {MONTHS[d.month-1]} {d.year}"

    @app.context_processor
    def edition():
        stamp = db().execute("SELECT MAX(last_seen_at) FROM shows").fetchone()[0]
        return dict(stamp=stamp)

    def titles(query=""):
        return db().execute("""SELECT s.*, (SELECT MIN(start_at) FROM performances p
                WHERE p.show_id=s.id AND start_at>=?) AS next_at FROM shows s
                WHERE active=1 AND instr(fold(title),fold(?))>0 ORDER BY fold(title),id""",
                (now(),query)).fetchall()

    def dates(when, venue="", month="", show_id=None, limit=None):
        where, values = [], []
        if when == "future":
            where.append("p.start_at>=?")
            values.append(now())
        for clause, value in (("p.venue=?", venue),("substr(p.start_at,1,7)=?", month),("s.id=?", show_id)):
            if value:
                where.append(clause)
                values.append(value)
        sql = "SELECT p.*,s.title,s.poster_path FROM performances p JOIN shows s ON s.id=p.show_id"
        sql += (" WHERE " + " AND ".join(where)) if where else ""
        sql += " ORDER BY p.start_at,fold(s.title),p.id"
        if limit:
            sql += " LIMIT ?"
            values.append(limit)
        return db().execute(sql,values).fetchall()

    @app.get("/")
    def home():
        upcoming = dates("future",limit=4)
        shows = titles()
        by_id = {s["id"]:s for s in shows}
        ordered = dict.fromkeys([e["show_id"] for e in upcoming] + list(by_id))
        featured = [by_id[i] for i in ordered if i in by_id and by_id[i]["poster_path"]][:2]
        return render_template("home.html",events=upcoming,featured=featured,shows=shows)

    @app.get("/shows")
    def repertoire():
        query = request.args.get("q","").strip()
        return render_template("shows.html",shows=titles(query),q=query)

    @app.get("/shows/<int:show_id>")
    def show(show_id):
        row = db().execute("SELECT * FROM shows WHERE id=?",(show_id,)).fetchone()
        if row is None:
            abort(404)
        return render_template("show.html",s=row,cast=json.loads(row["cast_json"]),
                               team=json.loads(row["team_json"]),events=dates("future",show_id=show_id))

    @app.get("/schedule")
    def calendar():
        when = "all" if request.args.get("period") == "all" else "future"
        venue = request.args.get("venue","")
        month = request.args.get("month","")
        months = [r[0] for r in db().execute("SELECT DISTINCT substr(start_at,1,7) FROM performances ORDER BY 1")]
        venues = [r[0] for r in db().execute("SELECT DISTINCT venue FROM performances WHERE venue IS NOT NULL ORDER BY 1")]
        return render_template("schedule.html",events=dates(when,venue,month),period=when,venue=venue,month=month,
                               months=months,venues=venues)

    @app.get("/posters/<name>")
    def poster(name):
        return send_from_directory(folder/"posters",name)

    @app.errorhandler(404)
    def missing(error):
        return render_template("404.html"),404

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1",port=5000)
