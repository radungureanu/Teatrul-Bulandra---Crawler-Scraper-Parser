import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from app import create_app
from crawler import sync
from database import connect
from network import BASE, local_url
from parsing import LIST, PROGRAM, clock, minutes

URL = BASE + "scaunele/"
IMG = BASE + "afis.jpg"
EVENT = PROGRAM + "scaunele-1/"
STAMP = "2026-12-05T12:00:00"


def repertoire():
    return f'''<div class="elementor-widget-wrap">
    <div class="elementor-widget-image"><a href="{URL}"><img src="{IMG}"></a></div>
    <h3>SCAUNELE</h3><h5>de Eugène Ionesco<br>regia Felix Alexa</h5></div>'''


def detail_page():
    return '''<h2 class="elementor-heading-title">Scaunele</h2>
    <h2 class="elementor-heading-title">Durata spectacolului: 1 oră şi 30 minute</h2>
    <div id="intro-tab" role="tabpanel"><p>Text <b>de probă</b>.</p></div>
    <div id="distribuie-tab" role="tabpanel"><p>OANA PELLEA (Bătrâna)</p>
    <p>Rol experimental <b>NUME TEST</b></p></div>'''


def event(title="Scaunele"):
    return dict(title=title, start="2026-12-06T19:00:00+00:00", end="2026-12-06T20:30:00+00:00",
                terms={"wcs_room":[{"name":"Toma Caragiu"}]}, permalink=EVENT,
                buttons={"main":{"custom_url":URL}}, excerpt="Spectacol pentru public de peste 14 ani")


class ProjectTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.rows = [event()]
        self.pages = {LIST:repertoire(), URL:detail_page(), IMG:b"\xff\xd8\xff"+b"test"}
        self.run_import()

    def fetch(self, url):
        if url == PROGRAM and PROGRAM not in self.pages:
            return "var EventsSchedule_8 = " + json.dumps({"feed":self.rows}) + ";"
        result = self.pages[url]
        if isinstance(result, Exception):
            raise result
        return result

    def run_import(self):
        return sync(self.fetch,self.folder,stamp=STAMP)

    def query(self,sql):
        db = connect(self.folder)
        try:
            return [dict(row) for row in db.execute(sql)]
        finally:
            db.close()

    def test_repeat_without_duplicates(self):
        before = self.query("SELECT * FROM performances")
        self.rows *= 2
        self.run_import()
        self.assertEqual(self.query("SELECT * FROM performances"),before)
        self.assertEqual(len(self.query("SELECT id FROM shows")),1)
        self.assertEqual(len(list((self.folder/"posters").iterdir())),1)

    def test_move_time_and_room(self):
        initial = self.query("SELECT id FROM performances")[0]["id"]
        self.rows[0].update(start="2026-12-07T18:00:00+00:00",
                            terms={"wcs_room":[{"name":"Liviu Ciulei"}]})
        self.run_import()
        records = self.query("SELECT id,venue,start_at FROM performances")
        self.assertEqual(records,[dict(id=initial,venue="Liviu Ciulei",start_at="2026-12-07T18:00:00")])

    def test_shared_url_and_missing_room(self):
        self.rows[0]["terms"] = {}
        self.rows.append(dict(self.rows[0],start="2026-12-09T19:00:00+00:00"))
        self.run_import()
        self.run_import()
        self.assertEqual(len(self.query("SELECT id FROM performances WHERE venue IS NULL")),2)

    def test_title_fallback(self):
        for buttons in ([], {"main": []}, {"main": {"custom_url": False}}):
            self.rows[0]["buttons"] = buttons
            self.run_import()
            record = self.query("SELECT start_at,end_at FROM performances")[0]
            self.assertEqual(record["start_at"], "2026-12-06T19:00:00")
            self.assertEqual(record["end_at"], "2026-12-06T20:30:00")
        self.rows[0]["title"] = "Scaunele!"
        self.run_import()
        self.assertEqual(len(self.query("SELECT id FROM performances")),1)

    def test_withdraw_future_preserve_history(self):
        self.rows.append(dict(event(),start="2026-11-20T19:00:00+00:00",permalink=PROGRAM+"arhiva/"))
        self.run_import()
        self.rows = []
        self.run_import()
        self.assertEqual(self.query("SELECT start_at FROM performances"),[{"start_at":"2026-11-20T19:00:00"}])

    def test_update_text_and_poster(self):
        old = self.query("SELECT * FROM shows")[0]
        self.pages[URL] = detail_page().replace("de probă","actualizat")
        self.pages[IMG] += b"new"
        self.run_import()
        new = self.query("SELECT * FROM shows")[0]
        self.assertEqual(old["id"],new["id"])
        self.assertIn("actualizat",new["description"])
        self.assertNotEqual(old["poster_hash"],new["poster_hash"])
        self.assertEqual((self.folder/"posters"/new["poster_path"]).read_bytes(),self.pages[IMG])

    def test_image_failure_preserves_previous(self):
        old = self.query("SELECT poster_path FROM shows")
        self.pages[IMG] = HTTPError(IMG,404,"absent",{},None)
        self.run_import()
        self.assertEqual(self.query("SELECT poster_path FROM shows"),old)

    def test_error_leaves_edition_intact(self):
        old = self.query("SELECT * FROM performances")
        for url in (PROGRAM,URL):
            self.pages[url] = "pagină indisponibilă"
            with self.assertRaises(ValueError):
                self.run_import()
            self.assertEqual(self.query("SELECT * FROM performances"),old)
            del self.pages[url]

    def test_ical_and_duration(self):
        e = event()
        e["buttons"]["main"]["ical"] = BASE+"?feed=wcs_ical&start=1796403600"
        self.assertEqual(clock(e,"start"),"2026-12-04T19:00:00")
        self.assertEqual(minutes("2 ore și 5 minute (cu pauză)"),125)
        self.assertEqual(minutes("1h 30'"),90)
        self.assertIsNone(local_url("https://example.org/"))

    def test_json_and_frontend(self):
        show = self.query("SELECT * FROM shows")[0]
        self.assertEqual(json.loads(show["cast_json"])[0],dict(name="OANA PELLEA",character="Bătrâna"))
        self.assertIn({"role":"Rol experimental","name":"NUME TEST"},json.loads(show["team_json"]))
        client = create_app(self.folder).test_client()
        with patch("app.now",return_value=STAMP):
            for url in ("/","/shows","/shows/1","/schedule","/schedule?venue=Toma+Caragiu"):
                data = client.get(url)
                self.assertEqual(data.status_code,200)
                self.assertIn(b"SCAUNELE",data.data)
            self.assertNotIn(b"SCAUNELE",client.get("/shows?q=nimic").data)
            self.assertNotIn(b"SCAUNELE",client.get("/schedule?month=2026-01").data)
            self.assertEqual(client.get("/shows/999").status_code,404)
            with client.get("/posters/"+show["poster_path"]) as image:
                self.assertEqual(image.data,self.pages[IMG])
        with patch("app.now",return_value="2030-01-01T00:00:00"):
            self.assertNotIn(b"SCAUNELE",client.get("/schedule").data)
            self.assertIn(b"SCAUNELE",client.get("/schedule?period=all").data)
