import html
import json
import re
from datetime import datetime
from urllib.parse import parse_qs, urlsplit

from bs4 import BeautifulSoup
from database import ZONE, fold
from network import BASE, local_url

LIST = BASE + "repertoriu-curent/"
PROGRAM = BASE + "program/"


def soup(raw):
    return BeautifulSoup(raw.decode("utf-8-sig") if isinstance(raw, bytes) else raw, "html.parser")


def clean(value):
    return " ".join(value.split())


def text(node):
    return clean(node.get_text(" ", strip=True)) if node else ""


def canonical(value):
    url = local_url(value)
    return url.split("?")[0].rstrip("/") + "/" if url else None


def key(title):
    return re.sub(r"[^a-z0-9]", "", fold(title))


def catalog(raw):
    items = {}
    for link in soup(raw).select(".elementor-widget-image a:has(img)"):
        card = link.find_parent(class_="elementor-widget-wrap")
        title = card.select_one("h3, h2, h4") if card else None
        url = canonical(link.get("href"))
        if not url or not text(title):
            continue
        credit = card.select_one("h5, h6")
        credit = text(credit)
        parts = re.split(r"\bregia\b\s*[:–-]?\s*", credit, maxsplit=1, flags=re.I)
        dual = re.match(r"text și regie\s*[:–-]?\s*(.+)", credit, re.I)
        author = re.match(r"(?:de|după)\s+(.+)", parts[0].strip(), re.I)
        items[url] = dict(source_url=url, title=text(title),
                          poster_source_url=local_url(link.img.get("src")),
                          author=dual[1] if dual else author[1] if author else None,
                          director=dual[1] if dual else parts[1] if len(parts) == 2 else None)
    if not items:
        raise ValueError("Repertoriul nu conține fișe recunoscute.")
    return items


def main_button(entry):
    # Calendarul trimite [] dacă nu mai afișează butoane pentru o seară.
    buttons = entry.get("buttons")
    main = buttons.get("main") if isinstance(buttons, dict) else None
    return main if isinstance(main, dict) else {}


def clock(entry, field):
    # Linkul iCal publică secunde UTC reale. Unele versiuni ale pluginului
    # atașează +00:00 orei de perete în câmpurile start/end.
    if not entry.get(field):
        return None
    ical = main_button(entry).get("ical") or ""
    seconds = parse_qs(urlsplit(ical).query).get(field, [""])[0]
    if seconds.isdigit():
        stamp = datetime.fromtimestamp(int(seconds), ZONE)
    else:
        stamp = datetime.fromisoformat(entry[field].replace("Z", "+00:00"))
    return stamp.replace(tzinfo=None).isoformat(timespec="seconds")


def schedule(raw, items):
    page = raw.decode("utf-8") if isinstance(raw, bytes) else raw
    match = re.search(r"\bvar\s+EventsSchedule_\d+\s*=\s*", page)
    if not match:
        raise ValueError("Calendarul EventsSchedule lipsește din pagina Program.")
    feed = json.JSONDecoder().raw_decode(page[match.end():])[0]["feed"]
    if not isinstance(feed, list):
        raise ValueError("Format de calendar necunoscut.")
    by_title = {key(v["title"]): url for url, v in items.items()}
    events = []
    for e in feed:
        if e.get("visible") is False:
            continue
        title = clean(html.unescape(e["title"]))
        link = canonical(main_button(e).get("custom_url"))
        url = link if link in items else by_title.get(key(title))
        if not url:
            if not link or link == BASE:
                raise ValueError(f"Spectacol neasociat în program: {title}")
            url = link
            items.setdefault(url, dict(title=title, source_url=url, author=None, director=None,
                                       poster_source_url=local_url(e.get("thumbnail"))))
        rooms = e.get("terms", {}).get("wcs_room", [])
        start = clock(e, "start")
        if not start:
            raise ValueError(f"Lipsește ora pentru {title}")
        excerpt = text(soup(e.get("excerpt") or ""))
        note = re.search(r"\b(anulat[ă]?|reprogramat[ă]?|suspendat[ă]?)\b", title+" "+excerpt, re.I)
        kind = re.search(r"\b(avanpremier[ăa]|premier[ăa]|spectacol invitat)\b", title, re.I)
        items[url].setdefault("event_text", excerpt)
        items[url].setdefault("event_duration", e.get("duration") or None)
        events.append(dict(show_url=url, start_at=start, end_at=clock(e,"end"),
                           venue=", ".join(html.unescape(r["name"]) for r in rooms) or None,
                           source_url=local_url(e.get("permalink")), status=note[0] if note else None,
                           performance_type=kind[0] if kind else None))
    return events


def lines(node):
    if not node:
        return []
    fragment = soup(str(node))
    # Pe unele fișe, două etichete de evidențiere împart același cuvânt.
    for bold in fragment.select("strong + strong, b + b"):
        previous = bold.previous_sibling
        if getattr(previous, "name", None) in ("strong", "b") and bold.get_text()[:1] in "ÉÈÊÁŐŰ":
            previous.append(bold.get_text())
            bold.decompose()
    for br in fragment.find_all("br"):
        br.replace_with("\n")
    for p in fragment.find_all(["p", "li", "h2", "h3", "h4", "div", "center"]):
        p.append("\n")
    return [re.sub(r"\s+([,.;!?])", r"\1", clean(s)) for s in fragment.get_text(" ").splitlines() if clean(s)]


def minutes(value):
    s = fold(value or "")
    hours = re.search(r"(\d+|o|doua)\s*(?:ore|ora|h)\b", s)
    mins = re.search(r"(\d+)\s*(?:de\s*)?(?:min|['’′])", s)
    h = {"o":1, "doua":2}.get(hours[1], 0) if hours else 0
    if hours and hours[1].isdigit():
        h = int(hours[1])
    return (h * 60 + (int(mins[1]) if mins else 0)) or None


def age(value):
    m = re.search(r"(?:sub|peste|de la|minimum|minim|împlinit)\s+(\d{1,2})\s*(?:de\s*)?ani|\b(\d{1,2})\s*\+", value, re.I)
    if not m:
        return None
    return "peste " + m[1] + " ani" if m[0].lower().startswith("peste") else (m[1] or m[2]) + "+"


def credits(block):
    cast, team = [], []
    def add(target, item):
        if item not in target:
            target.append(item)

    for line in lines(block):
        line = line.strip(" •*")
        if line.startswith("(*)") or len(line) > 160 or "www." in line:
            continue
        line = re.sub(r"\(\s*\*\s*\)", "", line)
        if line.lower().startswith("cu participarea "):
            add(cast, {"name": line[len("cu participarea "):].strip()})
            continue
        if not line or line.casefold().rstrip(":") in ("distribuție", "cu", "echipa artistică"):
            continue
        # În distribuție, teatrul scrie de obicei numele persoanelor cu majuscule.
        parts = re.match(r"^(.+?)\s*[:–]\s*(.+)$", line)
        role_name = re.match(r"^(.+?)\s+([A-ZÀ-ÖØ-ÞĂÂÎȘȚŞŢŐŰ]{2,}\b.*)$", line)
        actor = re.match(r"^(.+?)\s*\(\s*(.+?)\s*\)\s*[.,;]?$", line)
        if role_name and (role_name[1][0].islower() or
                          (not role_name[1].isupper() and not role_name[1].endswith("/"))):
            role, name = role_name.groups()
            add(team, {"role":role.strip(" :–-"), "name":name.strip()})
        elif actor:
            for name in re.split(r"\s*/\s*", actor[1]):
                add(cast, {"name": name.strip(" –-"), "character": actor[2].strip()})
        elif parts and not parts[1].isupper():
            add(team, {"role":parts[1].strip(), "name":parts[2].strip()})
        elif line.isupper() or (line.istitle() and len(line.split()) <= 5):
            for name in re.split(r"\s*/\s*", line):
                add(cast, {"name": name})
        elif re.match(r"^foto\s+", line, re.I):
            add(team, {"role":"foto", "name":line.split(None, 1)[1]})
    return cast, team


def detail(raw, item):
    page = soup(raw)
    for hidden in page.select(".elementor-hidden-desktop.elementor-hidden-tablet.elementor-hidden-mobile"):
        hidden.decompose()
    page = page.select_one('[data-elementor-type="wp-page"]') or page
    heads = [text(h) for h in page.select(".elementor-heading-title")]
    intro = page.select_one('[id^="intro"][role="tabpanel"], #intro-tab')
    people = page.select_one('[id^="distrib"][role="tabpanel"], #distribuie-tab')
    if not heads and not intro and not people:
        raise ValueError("Fișa nu conține secțiunile recunoscute")
    cast, team = credits(people)
    description = "\n\n".join(lines(intro)) or None
    data = {k:v for k,v in item.items() if not k.startswith("event_")}
    dur = next((m[1] for h in heads if (m := re.search(r"durata(?: spectacolului)?\s*:?\s*(\d.+)", h, re.I))), None)
    duration = dur or item.get("event_duration")
    full = " ".join(heads + lines(people)) + " " + (description or "")
    lang = re.search(r"(?:spectacol(?:ul)?\s+(?:se joacă\s+)?în limba|limba spectacolului\s*:)\s*([\w-]+)",full,re.I)
    author = next((re.sub(r"^(de|după)\s+", "", h, flags=re.I) for h in heads if re.match(r"^(de|după)\s+",h,re.I)),None)
    for h in page.select(".elementor-heading-title"):
        for line in lines(h):
            match = re.match(r"((?:traducere|adaptare|dramatizare|versiune)[^A-ZÀ-ÖĂÎȘȚŞŢ]*?)\s+([A-ZÀ-ÖĂÎȘȚŞŢ]{2,}.*)", line)
            if match:
                item_team = {"role":match[1].strip(), "name":match[2].strip()}
                if not any(fold(t["role"]) == fold(item_team["role"]) and fold(t["name"]) == fold(item_team["name"]) for t in team):
                    team.append(item_team)
    data.update(author=data["author"] or author or next((h for h in heads if h.lower().startswith("adaptare de ")), None), description=description,
                duration_text=duration, duration_minutes=minutes(duration),
                premiere_text=next((re.split("durata", h.partition(":")[2], flags=re.I)[0].strip() for h in heads if "premier" in fold(h) and h.partition(":")[2].strip()),None),
                age_recommendation=age(full) or age(item.get("event_text","")),
                language=lang[1] if lang else None,
                cast_json=json.dumps(cast,ensure_ascii=False),team_json=json.dumps(team,ensure_ascii=False))
    return data
