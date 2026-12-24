"""Sammelt Events aus allen Quellen und schreibt Outlook-Kalender (.ics) plus eine Liste neuer Events."""

import hashlib
import html
import json
import os
import re
import sys
import time
from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup

# ---------- Einstellungen ----------
BEZIRKE = [1, 2, 3, 4, 5, 6, 7, 8, 9, 18, 19]
PLZ = {f"1{b:02d}0" for b in BEZIRKE}
TAGE_VORAUS = 28
TAGE_BEHALTEN = 14  # vergangene Events so lange im Kalender lassen
WIEN = ZoneInfo("Europe/Vienna")

KATEGORIEN = ["Kinder", "Kulinarik", "Kultur"]
KALENDER = {
    "kalender-kinder.ics": ("Events Kinder", ["Kinder"]),
    "kalender-erwachsene.ics": ("Events Kulinarik, Kultur & Freizeit", ["Kulinarik", "Kultur"]),
}
# Im gemeinsamen Erwachsenen-Kalender zeigt ein Zeichen vor dem Titel die Art
TITEL_ZEICHEN = {"Kulinarik": "🍴 ", "Kultur": "🎭 "}
# Events mit diesen Titeln kommen nie in den Kalender (auf Wunsch ausgeblendet)
AUSGESCHLOSSEN = {"Zoom Ozean"}
# Kinder-Events nur, wenn sie ausdrücklich für 0 bis 2 Jahre sind (Alter bis 2 Jahre oder z.B. „Baby“ im Titel)
MAX_MINDESTALTER_MONATE = 24
KINDER_SPAETESTENS = "18:00"  # Kinder-Events, die um diese Zeit oder später beginnen, fallen weg
ALTER_RE = re.compile(
    r"(?:\bab\s*(?P<ab>\d{1,2}(?:[,.]5)?)\s*(?P<abe>Monat|Jahr|J\b))"
    r"|(?:\b(?P<von>\d{1,2}(?:[,.]5)?)\s*(?:-|–|bis)\s*(?P<bis>\d{1,2}(?:[,.]5)?)\s*(?P<vone>Monat|Jahr|J\b))"
    r"|(?:(?<![\d+])\b(?P<plus>\d{1,2})\s?\+(?![\d+]))",
    re.I,
)

BASIS = Path(__file__).resolve().parent.parent
ERGEBNISSE = BASIS / "ergebnisse"
STAND = ERGEBNISSE / "events.json"
NEU_DATEI = ERGEBNISSE / "neu-diese-woche.md"
TIPPS_DATEI = ERGEBNISSE / "wochen-tipps.md"  # kurze Fassung für Todoist

UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/130.0 Safari/537.36",
    "Accept-Language": "de-AT,de;q=0.9",
}
SESSION = requests.Session()
SESSION.headers.update(UA)

MONATE = {
    "jänner": 1, "januar": 1, "februar": 2, "märz": 3, "april": 4, "mai": 5, "juni": 6,
    "juli": 7, "august": 8, "september": 9, "oktober": 10, "november": 11, "dezember": 12,
}
MONAT_RE = "|".join(MONATE)


@dataclass
class Event:
    quelle: str
    titel: str
    start: str  # ISO, Wiener Ortszeit
    ende: str = ""
    ganztags: bool = False
    ort: str = ""
    beschreibung: str = ""
    link: str = ""
    ticket: str = ""  # z.B. "Ticket nötig", "Anmeldung nötig", "Eintritt frei"
    ticket_link: str = ""
    kategorie: str = "Kinder"
    uid: str = field(default="")

    def __post_init__(self):
        if not self.uid:
            roh = f"{self.quelle}|{self.titel}|{self.start}|{self.ort}"
            self.uid = hashlib.sha1(roh.encode()).hexdigest()[:16] + "@event-kalender"


def holen(url, **kw):
    for versuch in range(3):
        try:
            r = SESSION.get(url, timeout=30, **kw)
            r.raise_for_status()
            return r
        except requests.RequestException as fehler:
            if versuch == 2:
                raise
            print(f"  Neuer Versuch ({fehler})", file=sys.stderr)
            time.sleep(3)


def suppe(url, **kw):
    r = holen(url, **kw)
    return BeautifulSoup(r.content, "html.parser")


def text(el):
    return " ".join(el.get_text(" ", strip=True).split()) if el else ""


def html_zu_text(s):
    s = re.sub(r"<br\s*/?>", "\n", s or "")
    s = re.sub(r"<[^>]+>", "", s)
    return re.sub(r"\n{3,}", "\n\n", html.unescape(s)).strip()


def iso(d, hhmm=None):
    if hhmm:
        h, m = re.split(r"[:.]", hhmm)
        return datetime(d.year, d.month, d.day, int(h), int(m)).isoformat()
    return d.isoformat()


def im_zeitraum(d):
    heute = date.today()
    return heute <= d <= heute + timedelta(days=TAGE_VORAUS)


# ---------- Quellen ----------
def buechereien():
    daten = holen("https://buechereien.wien.gv.at/Portals/0/Files/stb_va/stb_va.json").json()["data"]
    plz_cache = {}
    events = []
    for e in daten:
        kats = json.loads(e.get("kategorie") or "[]")
        if not any(k.get("related") == "Kinderveranstaltung" for k in kats):
            continue
        beginn = datetime.fromisoformat(e["beginndatum"])
        if not im_zeitraum(beginn.date()):
            continue
        seite = e.get("zw_web") or ""
        if seite not in plz_cache:
            try:
                s = holen("https://buechereien.wien.gv.at/" + seite).text
                treffer = re.search(r"\b(1\d{2}0)\s+Wien", s)
                plz_cache[seite] = treffer.group(1) if treffer else ""
            except requests.RequestException:
                plz_cache[seite] = ""
        if plz_cache[seite] not in PLZ:
            continue
        urls = json.loads(e.get("url") or "[]")
        ticket_link = next((u["url"] for u in urls if u.get("url")), "")
        events.append(Event(
            quelle="Büchereien Wien",
            titel=e["titel"].strip(),
            start=beginn.isoformat(),
            ende=e.get("enddatum", "").replace(" ", "T"),
            ort=f"{e['ort']}, {plz_cache[seite]} Wien",
            beschreibung=html_zu_text(e.get("programm")),
            link="https://buechereien.wien.gv.at/B%C3%BCchereien-Wien/Veranstaltungen/Kinder",
            ticket="Anmeldung nötig" if ticket_link else "",
            ticket_link=ticket_link,
            uid=f"stb-{e['vast_id']}@event-kalender",
        ))
    return events


def falter():
    plz = "&".join(f"plz[]={p}" for p in sorted(PLZ))
    basis = f"https://www.falter.at/events/suche?is_4kids=true&region=Wien&{plz}"

    def seiten(url):
        for seite in range(1, 60):
            s = suppe(f"{url}&page={seite}")
            eintraege = s.select('#entries a[href*="/event/"]')
            if not eintraege:
                return
            yield from eintraege
            letzte = re.search(r"(\d{2}\.\d{2}\.\d{4})", text(eintraege[-1].find("time")))
            if letzte and datetime.strptime(letzte.group(1), "%d.%m.%Y").date() > date.today() + timedelta(days=TAGE_VORAUS):
                return

    mit_ticket = {a["href"] for a in seiten(basis + "&has_tickets=true")}
    ticket_links = {}
    gruppen = {}  # manche Shows laufen alle 15 Minuten: ein Eintrag pro Show und Tag
    for a in seiten(basis):
        zeit = text(a.find("time"))
        m = re.search(r"(\d{2}\.\d{2}\.\d{4})\s*(\d{1,2}:\d{2})?(?:\s*[–-]\s*(\d{1,2}:\d{2}))?", zeit)
        if not m:
            continue
        tag = datetime.strptime(m.group(1), "%d.%m.%Y").date()
        if not im_zeitraum(tag):
            continue
        von, bis = m.group(2), m.group(3)
        if von and bis:
            dauer = (datetime.strptime(bis, "%H:%M") - datetime.strptime(von, "%H:%M")).seconds / 3600
            if dauer >= 6:
                continue  # Dauerangebot wie Museumsöffnungszeiten
        href = a["href"]
        ticket, ticket_link = "", ""
        if href in mit_ticket:
            if href not in ticket_links:
                ticket_links[href] = falter_ticketlink(href)
            ticket, ticket_link = "Ticket nötig", ticket_links[href] or href
        orte = a.select("header > div")
        g = gruppen.setdefault((href, tag), {
            "titel": text(a.find("h2")), "ort": text(orte[0]) if orte else "",
            "ticket": ticket, "ticket_link": ticket_link, "zeiten": [], "bis": [],
        })
        if von and von not in g["zeiten"]:
            g["zeiten"].append(von)
        if bis:
            g["bis"].append(bis)

    events = []
    for (href, tag), g in gruppen.items():
        zeiten = sorted(g["zeiten"], key=lambda z: z.zfill(5))
        ende = max(g["bis"], key=lambda z: z.zfill(5)) if g["bis"] else ""
        if not ende and len(zeiten) > 1:
            letzte = datetime.strptime(zeiten[-1], "%H:%M") + timedelta(hours=1)
            ende = f"{letzte:%H:%M}"
        events.append(Event(
            quelle="Falter",
            titel=g["titel"],
            start=iso(tag, zeiten[0] if zeiten else None),
            ende=iso(tag, ende) if ende and zeiten else "",
            ganztags=not zeiten,
            ort=g["ort"],
            beschreibung=f"Beginnzeiten: {', '.join(zeiten)}" if len(zeiten) > 1 else "",
            link=href,
            ticket=g["ticket"],
            ticket_link=g["ticket_link"],
            uid=f"falter-{re.search(r'/event/(\d+)', href).group(1)}-{tag:%Y%m%d}@event-kalender",
        ))
    return events


def falter_ticketlink(href):
    try:
        s = suppe(href)
    except requests.RequestException:
        return ""
    for a in s.find_all("a", href=True):
        if re.search(r"ticket|karten|vorverkauf", text(a) + a["href"], re.I) and "falter.at" not in a["href"]:
            return a["href"]
    return ""


def babymamas():
    heute = date.today()
    montag = heute - timedelta(days=heute.weekday())
    roh = []
    for woche in range(TAGE_VORAUS // 7 + 1):
        wm = montag + timedelta(weeks=woche)
        s = suppe(f"https://www.babymamas.at/index.php/veranstaltungen/eventsnachwoche/{wm:%Y/%m/%d}")
        tag = None
        for el in s.select(".jev_daysnames, li.ev_td_li"):
            if "jev_daysnames" in (el.get("class") or []):
                m = re.match(r"(\d{1,2})\.\s*(\w+)", text(el))
                if m and m.group(2).lower() in MONATE:
                    monat = MONATE[m.group(2).lower()]
                    jahr = wm.year + (1 if monat < wm.month else 0)
                    tag = date(jahr, monat, int(m.group(1)))
                continue
            a = el.find("a", class_="ev_link_row")
            if not a or not tag:
                continue
            zeile = text(el)
            bezirk = re.search(r"(\d{1,2})\.\s*Bezirk", zeile)
            if not bezirk or int(bezirk.group(1)) not in BEZIRKE:
                continue
            zeiten = re.findall(r"\d{1,2}:\d{2}", zeile)
            roh.append((woche, tag, zeiten, text(a), "https://www.babymamas.at" + a["href"], int(bezirk.group(1))))

    wochen_pro_titel = Counter()
    for titel in {(r[0], r[3]) for r in roh}:
        wochen_pro_titel[titel[1]] += 1

    events, gesehen = [], set()
    for woche, tag, zeiten, titel, link, bezirk in roh:
        if wochen_pro_titel[titel] >= 3 or not im_zeitraum(tag):
            continue
        schluessel = (titel, tag, tuple(zeiten))
        if schluessel in gesehen:
            continue
        gesehen.add(schluessel)
        events.append(Event(
            quelle="Babymamas",
            titel=titel,
            start=iso(tag, zeiten[0] if zeiten else None),
            ende=iso(tag, zeiten[1]) if len(zeiten) > 1 else "",
            ganztags=not zeiten,
            ort=f"{bezirk}. Bezirk",
            link=link,
            ticket="Infos & Anmeldung beim Veranstalter",
            ticket_link=link,
        ))
    return events


def wienxtra():
    events = []
    for seite in range(1, 40):
        s = suppe(f"https://wienxtra.at/kinder/veranstaltungen/?tx_solr%5Bpage%5D={seite}")
        karten = s.select("div.card[id^=card-]")
        if not karten:
            break
        for k in karten:
            t = k.find("time")
            if not t or not t.get("datetime"):
                continue
            beginn = datetime.fromisoformat(t["datetime"]).astimezone(WIEN).replace(tzinfo=None)
            if not im_zeitraum(beginn.date()):
                continue
            ort = text(k.select_one(".card-subtitle"))
            plz = re.search(r"\b(1\d{2}0)\b", ort)
            if not plz or plz.group(1) not in PLZ:
                continue
            link = k.find("a", href=re.compile(r"/kinder/event/"))
            link = link["href"] if link else "https://wienxtra.at/kinder/veranstaltungen/"
            if link.startswith("/"):
                link = "https://wienxtra.at" + link
            badges = " ".join(text(b) for b in k.select(".badge, .footer-badges li"))
            if re.search(r"ausgebucht", badges, re.I):
                ticket = "Ausgebucht"
            elif re.search(r"gratis|ohne anmeldung", badges, re.I):
                ticket = "Gratis / ohne Anmeldung" if re.search("ohne anmeldung", badges, re.I) else "Gratis"
            elif re.search(r"anmeldung", badges, re.I):
                ticket = "Anmeldung nötig"
            else:
                ticket = "Infos & Anmeldung beim Veranstalter"
            events.append(Event(
                quelle="wienXtra",
                titel=text(k.select_one(".card-title")),
                start=beginn.isoformat(),
                ort=ort,
                beschreibung=badges,
                link=link,
                ticket=ticket,
                ticket_link=link if "nötig" in ticket or "Veranstalter" in ticket else "",
                uid=f"wx-{k['id']}-{beginn:%Y%m%d%H%M}@event-kalender",
            ))
        if not s.find("a", href=re.compile(rf"tx_solr%5Bpage%5D={seite + 1}\b")):
            break
    return events


NZ_STANDORTE = {1: "1020", 2: "1030", 3: "1060", 4: "1070", 5: "1080"}


def nachbarschaftszentren():
    events = []
    for standort, plz in NZ_STANDORTE.items():
        if plz not in PLZ:
            continue
        for start in range(0, 400, 20):
            s = suppe(
                "https://nachbarschaftszentren.at/angebote/search-result?layout=table&id=0"
                f"&category_id=10&location_id={standort}&filter_order=tbl.event_date"
                f"&filter_order_Dir=ASC&start={start}"
            )
            zeilen = s.select("table tr")[1:]
            if not zeilen:
                break
            zu_spaet = False
            for z in zeilen:
                a = z.find("a", class_="eb-event-link")
                beginn = text(z.find("td", attrs={"data-content": "Beginn"}))
                m = re.search(r"(\d{2}\.\d{2}\.\d{4}),?\s*(\d{1,2}[.:]\d{2})?", beginn)
                if not a or not m:
                    continue
                tag = datetime.strptime(m.group(1), "%d.%m.%Y").date()
                if tag > date.today() + timedelta(days=TAGE_VORAUS):
                    zu_spaet = True
                    break
                if not im_zeitraum(tag):
                    continue
                link = "https://nachbarschaftszentren.at" + a["href"]
                events.append(Event(
                    quelle="Nachbarschaftszentren",
                    titel=text(a),
                    start=iso(tag, m.group(2)),
                    ganztags=not m.group(2),
                    ort=f"{text(z.find('td', attrs={'data-content': 'Veranstalter'}))}, {plz} Wien",
                    link=link,
                ))
            if zu_spaet or len(zeilen) < 20:
                break
    return events


KULINARIK_WOERTER = r"essen|küche|koch|restaurant|wein|bier|markt|kulinar|genuss|food|café|kaffee|brunch|dinner|bar\b|cocktail|verkostung"


def stadtspionin():
    seite = "https://www.diestadtspionin.at/tipps/tipps.php"
    s = BeautifulSoup(holen(seite).text, "html.parser")
    titel_el = s.find("h4")
    if not titel_el:
        return []
    titel = text(titel_el)
    rubrik = text(s.find("h1"))
    web = s.find("a", string=re.compile(r"Web"))
    web_link = web["href"] if web and web.get("href", "").startswith("http") else ""
    for x in s(["script", "style"]):
        x.decompose()
    inhalt = " ".join(s.get_text(" ", strip=True).split())
    anfang = inhalt.find(titel)
    ende = inhalt.find("BISHER ERSCHIENEN")
    artikel = inhalt[anfang:ende if ende > 0 else None]
    # Ort und Termin stehen nach dem Gruß "Eure StadtSpionin" am Ende des Tipps
    gruss = artikel.rfind("StadtSpionin")
    eckdaten = artikel[gruss + len("StadtSpionin"):] if gruss > 0 else artikel[-300:]

    daten = list(re.finditer(rf"(\d{{1,2}})\.\s*({MONAT_RE})(?:\s+(\d{{4}}))?", eckdaten, re.I))
    if not daten:
        return []
    m = daten[0]
    heute = date.today()
    monat = MONATE[m.group(2).lower()]
    jahr = int(m.group(3)) if m.group(3) else heute.year + (1 if monat < heute.month - 6 else 0)
    tag = date(jahr, monat, int(m.group(1)))
    if not im_zeitraum(tag):
        return []
    zeiten = re.findall(r"(\d{1,2}(?:[:.]\d{2})?)\s*(?=bis|–|-|Uhr)", eckdaten[m.end():m.end() + 60])
    zeiten = [z if re.search("[:.]", z) else z + ":00" for z in zeiten[:2]]
    adresse = re.search(r"([^.]{3,90}?\b1\d{2}0 Wien)", eckdaten)
    frei = re.search(r"eintritt frei|gratis|kostenlos", eckdaten, re.I)
    preis = re.search(r"(\d+[,.]?\d*\s*(?:€|Euro))", eckdaten)
    kategorie = "Kulinarik" if re.search(KULINARIK_WOERTER, f"{rubrik} {titel}", re.I) else "Kultur"
    return [Event(
        quelle="Die Stadtspionin",
        titel=titel,
        start=iso(tag, zeiten[0] if zeiten else None),
        ende=iso(tag, zeiten[1]) if len(zeiten) > 1 else "",
        ganztags=not zeiten,
        ort=adresse.group(1).strip(" ,") if adresse else "",
        beschreibung=artikel[len(titel):gruss if gruss > 0 else None].strip()[:1500],
        link=web_link or seite,
        ticket="Eintritt frei" if frei else (f"Ticket nötig ({preis.group(1)})" if preis else ""),
        ticket_link="" if frei else web_link,
        kategorie=kategorie,
    )]


# Stadt Wien: Arten laut Veranstaltungsdatenbank
STADTWIEN_OHNE = {
    "Für Kinder", "Kinder", "Familien", "Fachveranstaltung", "Ferien", "6 bis 10 Jahre", "10 bis 14 Jahre",
    "14 bis 18 Jahre", "Online",
}
STADTWIEN_KULINARIK = {"Kulinarik", "Lebensmittelmarkt"}
STADTWIEN_KULTUR = {
    "Musik", "Bühne", "Ausstellung", "Literatur", "Film", "Fest", "Festival", "Markt", "Kunstmarkt", "Flohmarkt",
    "Führung", "Kreativ", "Clubkultur", "Ball", "Tanz", "Spaziergang", "Kultur",
}
VIELE_TERMINE = 6  # ab so vielen Terminen im Zeitraum nur ein Eintrag "läuft bis …"


def stadtwien():
    """Veranstaltungen der Stadt Wien, Lizenz CC BY 4.0."""
    events = []
    for eintrag in holen("https://www.wien.gv.at/veranstaltungen.json").json()["features"]:
        url = eintrag["properties"]["url"]
        try:
            s = suppe(url)
        except requests.RequestException as fehler:
            print(f"  Übersprungen: {url} ({fehler})", file=sys.stderr)
            continue
        time.sleep(0.2)
        d = next((x for x in map(json_lesen, s.find_all("script", type="application/ld+json")) if x.get("@type") == "Event"), None)
        if d:
            events += stadtwien_event(d, url)
    return events


def json_lesen(el):
    try:
        daten = json.loads(el.string or "")
    except ValueError:
        return {}
    return daten if isinstance(daten, dict) else {}


def stadtwien_event(d, url):
    arten = {re.sub(r"\s*\[.*", "", p["name"]) for p in d.get("additionalProperty", [])}
    if arten & STADTWIEN_OHNE:
        return []
    kategorie = "Kulinarik" if arten & STADTWIEN_KULINARIK else "Kultur" if arten & STADTWIEN_KULTUR else ""
    adresse = next((a for a in d.get("addresses", []) if a.get("postalCode") in PLZ), None)
    if not kategorie or not adresse:
        return []

    termine, ende_gesamt = [], None
    for t in d.get("subEvent") or [d]:
        if not t.get("startDate"):
            continue
        von = datetime.fromisoformat(t["startDate"]).replace(tzinfo=None)
        bis = datetime.fromisoformat(t["endDate"]).replace(tzinfo=None) if t.get("endDate") else None
        if bis and bis - von > timedelta(hours=24):  # läuft durchgehend, z.B. eine Ausstellung
            tag = max(von.date(), date.today())
            if im_zeitraum(tag) and bis.date() >= tag:
                termine.append((datetime.combine(tag, datetime.min.time()), None))
                ende_gesamt = bis.date()
        elif im_zeitraum(von.date()):
            termine.append((von, bis if bis and bis > von else None))
    if not termine:
        return []
    termine.sort(key=lambda t: t[0])
    if len(termine) >= VIELE_TERMINE:
        alle = [datetime.fromisoformat(t["startDate"]).date() for t in d["subEvent"] if t.get("startDate")]
        ende_gesamt = max(alle)
        termine = [(datetime.combine(termine[0][0].date(), datetime.min.time()), None)]

    titel = html.unescape(d["name"]).strip()
    if ende_gesamt and ende_gesamt > termine[0][0].date():
        titel += f" (läuft bis {ende_gesamt.day}.{ende_gesamt.month}.)"
    preise = sorted({a["price"] for a in d.get("offers", []) if a.get("price")})
    ticket = ""
    if d.get("isAccessibleForFree"):
        ticket = "Gratis"
    elif preise:
        ticket = f"Ticket nötig (ab {preise[0]:g} €)".replace(".", ",")
    web = (d.get("organizer") or {}).get("url") or ""
    ort = ", ".join(x.strip() for x in (adresse.get("name"), adresse.get("street"), f"{adresse['postalCode']} Wien") if x and x.strip())
    kennung = url.rstrip("/").rsplit("/", 1)[-1]
    return [Event(
        quelle="Stadt Wien",
        titel=titel,
        start=von.isoformat() if bis else (von.date().isoformat() if ende_gesamt else von.isoformat()),
        ende=bis.isoformat() if bis else "",
        ganztags=bool(ende_gesamt),
        ort=ort,
        beschreibung=html.unescape(d.get("description") or "") + "\n(Daten: Stadt Wien, CC BY 4.0)",
        link=url,
        ticket=ticket,
        ticket_link=web if preise and web.startswith("http") else "",
        kategorie=kategorie,
        uid=f"stadtwien-{kennung}" + ("" if ende_gesamt else f"-{von:%Y%m%d%H%M}") + "@event-kalender",
    ) for von, bis in termine]


QUELLEN = [buechereien, falter, babymamas, wienxtra, nachbarschaftszentren, stadtspionin, stadtwien]


def mindestalter_monate(e):
    """Kleinstes genanntes Mindestalter in Monaten, oder None ohne Altersangabe."""
    werte = []
    for m in ALTER_RE.finditer(f"{e['titel']} {e['beschreibung']}"):
        zahl, einheit = (m["ab"], m["abe"]) if m["ab"] else (m["von"], m["vone"]) if m["von"] else (m["plus"], "Jahr")
        zahl = float(zahl.replace(",", "."))
        werte.append(zahl if einheit.lower().startswith("monat") else zahl * 12)
    return min(werte) if werte else None


def altersangabe(e):
    """Lesbare Altersangabe zum Event, z.B. „ab 2 Jahren“ oder „0–3 Jahre“, sonst leer."""
    angaben = []
    for m in ALTER_RE.finditer(f"{e['titel']} {e['beschreibung']}"):
        if m["ab"]:
            einheit = "Monat" if m["abe"].lower().startswith("monat") else "Jahr"
            text = f"ab {m['ab']} {einheit}" + ("" if m["ab"] == "1" else "en")
        elif m["von"]:
            text = f"{m['von']}–{m['bis']} {'Monate' if m['vone'].lower().startswith('monat') else 'Jahre'}"
        else:
            text = f"ab {m['plus']} Jahr" + ("" if m["plus"] == "1" else "en")
        if text not in angaben:
            angaben.append(text)
    return ", ".join(angaben[:2])


def passt(e):
    if e["titel"] in AUSGESCHLOSSEN:
        return False
    if re.search(r"ausgebucht", f"{e['ticket']} {e['titel']}", re.I):
        return False
    if e["kategorie"] == "Kinder":
        if not e["ganztags"] and e["start"][11:16] >= KINDER_SPAETESTENS:
            return False
        return fuer_babys(e)  # nur Events, die ausdrücklich für Babys oder bis 2 Jahre sind
    return True


# ---------- Kalender schreiben ----------
def ics_text(s):
    return (s or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r", "").replace("\n", "\\n")


def falten(zeile):
    roh = zeile.encode("utf-8")
    if len(roh) <= 75:
        return zeile
    teile, aktuell = [], b""
    for zeichen in zeile:
        b = zeichen.encode("utf-8")
        if len(aktuell) + len(b) > (75 if not teile else 74):
            teile.append(aktuell.decode("utf-8"))
            aktuell = b""
        aktuell += b
    teile.append(aktuell.decode("utf-8"))
    return "\r\n ".join(teile)


def utc(iso_zeit):
    return datetime.fromisoformat(iso_zeit).replace(tzinfo=WIEN).astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def wiederkehrend(events):
    """Titel, die an mindestens zwei verschiedenen Tagen vorkommen."""
    tage = {}
    for e in events:
        tage.setdefault((e["kategorie"], e["titel"].strip().lower()), set()).add(e["start"][:10])
    return {k for k, v in tage.items() if len(v) >= 2}


def ist_wiederkehrend(e, wiederholt):
    return (e["kategorie"], e["titel"].strip().lower()) in wiederholt


def vevent(e, wiederholt=frozenset()):
    jetzt = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    titel = (
        TITEL_ZEICHEN.get(e["kategorie"], "")
        + ("🔁 " if ist_wiederkehrend(e, wiederholt) else "")
        + ("🎟 " if "nötig" in e["ticket"] else "")
        + e["titel"]
    )
    alter = altersangabe(e) if e["kategorie"] == "Kinder" and not ALTER_RE.search(e["titel"]) else ""
    if alter:
        titel += f" ({alter})"
    beschreibung = [e["beschreibung"]] if e["beschreibung"] else []
    if e["ticket"]:
        beschreibung.append(f"Tickets/Anmeldung: {e['ticket']}" + (f" – {e['ticket_link']}" if e["ticket_link"] else ""))
    beschreibung.append(f"Quelle: {e['quelle']} – {e['link']}")
    zeilen = ["BEGIN:VEVENT", f"UID:{e['uid']}", f"DTSTAMP:{jetzt}"]
    if e["ganztags"]:
        d = date.fromisoformat(e["start"][:10])
        zeilen += [f"DTSTART;VALUE=DATE:{d:%Y%m%d}", f"DTEND;VALUE=DATE:{d + timedelta(days=1):%Y%m%d}"]
    else:
        ende = e["ende"] or (datetime.fromisoformat(e["start"]) + timedelta(hours=1)).isoformat()
        if ende <= e["start"]:
            ende = (datetime.fromisoformat(e["start"]) + timedelta(hours=1)).isoformat()
        zeilen += [f"DTSTART:{utc(e['start'])}", f"DTEND:{utc(ende)}"]
    zeilen += [
        f"SUMMARY:{ics_text(titel)}",
        f"LOCATION:{ics_text(e['ort'])}",
        f"DESCRIPTION:{ics_text(chr(10).join(beschreibung))}",
        f"URL:{e['ticket_link'] or e['link']}",
        f"CATEGORIES:{ics_text(e['kategorie'])}",
        "END:VEVENT",
    ]
    return zeilen


def kalender_schreiben(events):
    wiederholt = wiederkehrend(events.values())
    for datei, (name, kategorien) in KALENDER.items():
        zeilen = [
            "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Event Kalender//DE", "CALSCALE:GREGORIAN",
            "METHOD:PUBLISH", f"X-WR-CALNAME:{name}", "X-WR-TIMEZONE:Europe/Vienna",
            "REFRESH-INTERVAL;VALUE=DURATION:PT12H", "X-PUBLISHED-TTL:PT12H",
        ]
        for e in sorted(events.values(), key=lambda x: x["start"]):
            if e["kategorie"] in kategorien:
                zeilen += vevent(e, wiederholt)
        zeilen.append("END:VCALENDAR")
        (ERGEBNISSE / datei).write_text("\r\n".join(falten(z) for z in zeilen) + "\r\n", encoding="utf-8", newline="")


# ---------- Wöchentliche Übersicht ----------
def datum_lesbar(e):
    d = datetime.fromisoformat(e["start"])
    tage = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
    return f"{tage[d.weekday()]} {d:%d.%m.}" + ("" if e["ganztags"] else f" {d:%H:%M}")


def md(s):
    return (s or "").replace("|", "/").replace("\n", " ")


BABY_RE = re.compile(r"baby|babys|krabbel|kleinkind|eltern-kind|mama|(?<![\d.])0\s*[-–]\s*\d", re.I)
TOP_ANZAHL = 10
TICKET_ANZAHL = 30


def fuer_babys(e):
    if e["kategorie"] != "Kinder":
        return False
    alter = mindestalter_monate(e)
    return (alter is not None and alter <= MAX_MINDESTALTER_MONATE) or bool(BABY_RE.search(e["titel"]))


def je_titel_einmal(events):
    gesehen, ergebnis = set(), []
    for e in events:
        schluessel = e["titel"].strip().lower()
        if schluessel not in gesehen:
            gesehen.add(schluessel)
            ergebnis.append(e)
    return ergebnis


def top_der_woche(stand, wiederholt):
    heute = date.today().isoformat()
    bis = (date.today() + timedelta(days=7)).isoformat()
    woche = sorted((e for e in stand.values() if heute <= e["start"][:10] < bis), key=lambda x: x["start"])

    def rang(e):
        wochenende = datetime.fromisoformat(e["start"]).weekday() >= 5
        return (not fuer_babys(e), ist_wiederkehrend(e, wiederholt), not wochenende, e["start"])

    return sorted(je_titel_einmal(sorted(woche, key=rang))[:TOP_ANZAHL], key=lambda x: x["start"])


def tickets_spaeter(stand):
    ab = (date.today() + timedelta(days=7)).isoformat()
    liste = sorted((e for e in stand.values() if e["start"][:10] >= ab and "nötig" in e["ticket"]), key=lambda x: x["start"])
    return je_titel_einmal(liste)[:TICKET_ANZAHL]


def tabelle(events, wiederholt):
    zeilen = ["| Wann | Event | Wo | Kategorie | Hinweis |", "|---|---|---|---|---|"]
    for e in events:
        zeichen = ("🔁 " if ist_wiederkehrend(e, wiederholt) else "") + ("👶 " if fuer_babys(e) else "")
        hinweis = f"[{md(e['ticket'])}]({e['ticket_link']})" if e["ticket_link"] else md(e["ticket"])
        if e["kategorie"] == "Kinder" and altersangabe(e):
            hinweis = f"Alter: {altersangabe(e)}" + (f" · {hinweis}" if hinweis else "")
        zeilen.append(f"| {datum_lesbar(e)} | {zeichen}[{md(e['titel'])}]({e['link']}) | {md(e['ort'])} | {e['kategorie']} | {hinweis} |")
    return zeilen + [""]


def liste(events, wiederholt):
    zeilen = []
    for e in events:
        zeichen = ("👶 " if fuer_babys(e) else "") + ("🔁 " if ist_wiederkehrend(e, wiederholt) else "")
        alter = f"Alter: {altersangabe(e)}" if e["kategorie"] == "Kinder" and altersangabe(e) else ""
        teile = [datum_lesbar(e), f"{zeichen}[{md(e['titel'])}]({e['ticket_link'] or e['link']})", alter, md(e["ort"]), md(e["ticket"])]
        zeilen.append("- " + " · ".join(t for t in teile if t))
    return zeilen


def tipps_schreiben(stand):
    wiederholt = wiederkehrend(stand.values())
    teile = [f"Woche ab {date.today():%d.%m.%Y}", "👶 = für Babys und Kleinkinder, 🔁 = an mehreren Tagen", ""]
    teile += [f"**⭐ Die besten Events der kommenden Woche**", *liste(top_der_woche(stand, wiederholt), wiederholt), ""]
    teile += ["**🎟 Später, aber jetzt schon Ticket besorgen**", *liste(tickets_spaeter(stand), wiederholt), ""]
    teile.append("Alle Events: Outlook-Kalender „Kinder Events“ und „Kulinarik, Kultur & Freizeit“")
    TIPPS_DATEI.write_text("\n".join(teile), encoding="utf-8")


def uebersicht_schreiben(neue, stand):
    tipps_schreiben(stand)
    wiederholt = wiederkehrend(stand.values())
    teile = [f"Bezirke {', '.join(map(str, BEZIRKE))}. 👶 = für Babys und Kleinkinder, 🔁 = an mehreren Tagen.\n"]
    top = top_der_woche(stand, wiederholt)
    if top:
        teile.append(f"## ⭐ Die {len(top)} besten Events der kommenden Woche\n")
        teile += tabelle(top, wiederholt)
    tickets = tickets_spaeter(stand)
    if tickets:
        teile.append("## 🎟 Später, aber jetzt schon Ticket besorgen\n")
        teile += tabelle(tickets, wiederholt)
    if not top and not tickets and not neue:
        NEU_DATEI.unlink(missing_ok=True)
        return
    neue = sorted(neue, key=lambda x: x["start"])
    if neue:
        teile.append(f"## Alle {len(neue)} neuen Events\n")
    mit_ticket = [e for e in neue if "nötig" in e["ticket"]]
    if mit_ticket:
        teile.append("### 🎟 Ticket oder Anmeldung nötig\n")
        teile.append("| Wann | Event | Wo | Kategorie | Buchen |\n|---|---|---|---|---|")
        for e in mit_ticket:
            teile.append(f"| {datum_lesbar(e)} | [{md(e['titel'])}]({e['link']}) | {md(e['ort'])} | {e['kategorie']} | [{md(e['ticket'])}]({e['ticket_link'] or e['link']}) |")
        teile.append("")
    for kategorie in KATEGORIEN:
        liste = [e for e in neue if e["kategorie"] == kategorie and e not in mit_ticket]
        if not liste:
            continue
        teile.append(f"### {kategorie}\n")
        teile.append("| Wann | Event | Wo | Hinweis |\n|---|---|---|---|")
        for e in liste:
            hinweis = f"[{md(e['ticket'])}]({e['ticket_link']})" if e["ticket_link"] else md(e["ticket"])
            teile.append(f"| {datum_lesbar(e)} | [{md(e['titel'])}]({e['link']}) | {md(e['ort'])} | {hinweis} |")
        teile.append("")
    inhalt = "\n".join(teile)
    if len(inhalt) > 60000:
        inhalt = inhalt[:60000].rsplit("\n", 1)[0] + "\n\n… gekürzt, alle Events stehen im Kalender."
    NEU_DATEI.write_text(inhalt, encoding="utf-8")


def main():
    ERGEBNISSE.mkdir(exist_ok=True)
    stand = json.loads(STAND.read_text(encoding="utf-8")) if STAND.exists() else {}
    heute = datetime.now().isoformat(timespec="seconds")
    neue, fehler = [], []
    for quelle in QUELLEN:
        try:
            gefunden = quelle()
            print(f"{quelle.__name__}: {len(gefunden)} Events")
        except Exception as e:  # eine kaputte Quelle soll die anderen nicht stoppen
            fehler.append(f"{quelle.__name__}: {e}")
            print(f"FEHLER {quelle.__name__}: {e}", file=sys.stderr)
            continue
        for ev in gefunden:
            eintrag = asdict(ev)
            if not passt(eintrag):
                continue
            if ev.uid in stand:
                eintrag["erstmals_gesehen"] = stand[ev.uid].get("erstmals_gesehen", heute)
            else:
                eintrag["erstmals_gesehen"] = heute
                neue.append(eintrag)
            stand[ev.uid] = eintrag

    grenze = (datetime.now() - timedelta(days=TAGE_BEHALTEN)).isoformat()
    stand = {k: v for k, v in stand.items() if v["start"] >= grenze and passt(v)}
    if os.environ.get("ALLE_ALS_NEU") == "true":  # Komplett-Übersicht auf Wunsch
        neue = [v for v in stand.values() if v["start"][:10] >= date.today().isoformat()]

    STAND.write_text(json.dumps(stand, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    kalender_schreiben(stand)
    uebersicht_schreiben(neue, stand)
    print(f"Gesamt: {len(stand)} Events, neu: {len(neue)}")
    if fehler:
        print("Fehler bei: " + "; ".join(fehler), file=sys.stderr)
        if len(fehler) == len(QUELLEN):
            sys.exit(1)


if __name__ == "__main__":
    main()
