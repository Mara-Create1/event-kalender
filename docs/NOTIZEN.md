# Notizen

## Quellen

| Quelle | Link | Kategorie |
|---|---|---|
| Büchereien Wien (Kinder) | https://buechereien.wien.gv.at/B%C3%BCchereien-Wien/Veranstaltungen/Kinder | Kinder |
| Falter Events für Kinder | https://www.falter.at/events/suche?is_4kids=true | Kinder |
| Babymamas | https://babymamas.at/index.php/veranstaltungen/ | Kinder |
| wienXtra Kinder | https://wienxtra.at/kinder/veranstaltungen/ | Kinder |
| Nachbarschaftszentren | https://nachbarschaftszentren.at/angebote/search-result?layout=table | Kinder |
| Die Stadtspionin (Wochentipp) | https://www.diestadtspionin.at/tipps/tipps.php | Erwachsene: Kultur oder Kulinarik |
| Stadt Wien (seit 15.12.2026) | https://www.wien.gv.at/veranstaltungen | Kultur & Freizeit, Kulinarik |
| Gabel & Glas | https://www.gabelundglas.com/ausgaben | Kulinarik (noch offen, siehe unten) |

## Entscheidungen
- 14.12.2026: Projekt angelegt. Nur Bezirke 1 bis 9, 18 und 19, Zeitraum jeweils 4 Wochen voraus.
- Automatisch aktualisierter Kalender über GitHub, kein einmaliger Import.
- Zwei Kalender, damit Outlook sie in eigenen Farben zeigt: Kinder sowie Kulinarik, Kultur & Freizeit (seit 14.12.2026 zusammengelegt). Im Erwachsenen-Kalender zeigt 🍴 Kulinarik und 🎭 Kultur & Freizeit.
- Wöchentliche E-Mail mit neuen Events, Events mit Ticket oder Anmeldung hervorgehoben, jeweils mit Link.
- Babymamas: Wöchentlich wiederkehrende Kurse (gleicher Titel in 3 oder mehr Wochen) werden weggelassen, sonst wird der Kalender unübersichtlich.
- Falter: Ganztägige Dauerangebote (z.B. Museumsöffnungszeiten, 6 Stunden oder länger) werden weggelassen.
- 15.12.2026: Stadt Wien als Quelle für Erwachsene aufgenommen (offene Daten, Lizenz CC BY 4.0, Quellenangabe steht bei jedem Event). Kinder-, Familien-, Fach- und Online-Veranstaltungen werden weggelassen. Läuft etwas an vielen Tagen, gibt es nur einen Eintrag „läuft bis …“.
- Falstaff sperrt automatische Zugriffe und wird nicht ausgelesen.
- 19.12.2026: Einzelne Events lassen sich per Titel dauerhaft ausblenden (Liste `AUSGESCHLOSSEN` in `scripts/kalender.py`). Bisher: „Zoom Ozean“ (tägliches Dauerangebot im Zoom Kindermuseum).
- 24.12.2026: Kinder-Kalender nur für 0 bis 2 Jahre. Steht ein Mindestalter über 2 Jahren dabei (z.B. „ab 4 Jahren“, „3–6 Jahre“), fällt das Event weg. Events ohne Altersangabe bleiben vorerst drin (Mara: „Lass sie im Moment drinnen.“). Am selben Tag geändert: Nur noch Events, die ausdrücklich für 0 bis 2 Jahre sind (Altersangabe bis 2 Jahre oder z.B. „Baby“, „Krabbel“, „Eltern-Kind“ im Titel). Events ohne Altersangabe fallen weg.
- 24.12.2026: Wiederkehrende Events bekommen 🔁 vor dem Titel (gleicher Titel an mindestens zwei verschiedenen Tagen im Kalender).
- 24.12.2026: Wochen-Übersicht beginnt mit den 10 besten Events der kommenden 7 Tage (zuerst für Babys/0–2 Jahre, dann einmalige vor wiederkehrenden, dann Wochenende) und einer Liste späterer Events mit Ticket (bis zu 30). Danach wie bisher alle neuen Events.
- 24.12.2026: Kinder-Events, die um 18 Uhr oder später beginnen, fallen weg. Gibt es eine Altersangabe, steht sie in Klammern hinter dem Titel und in den Wochen-Tipps als „Alter: …“.
- 24.12.2026: Ausgebuchte Events werden nicht mehr gezeigt.
- 16.12.2026: Events aus Eltern-Gruppen trägt Claude von Hand in den Kinder-Kalender ein, wenn Mara sie als Text oder Screenshot schickt (etwa einmal pro Woche). Nur öffentliche Veranstaltungen, keine privaten Treffen, Namen oder Nummern, weil der Kalender öffentlich ist.

## Offen
- Für Kulinarik gibt es erst wenige Termine, weitere Quellen gesucht.
- Falter untersagt KI-Programmen in seiner robots.txt das Auslesen. Prüfen, ob die bestehende Falter-Quelle bleiben soll.
- Gabel & Glas zeigt ganze Ausgaben nur angemeldeten Lesern. Wie die Termine von dort reinkommen, ist noch zu klären.

## Kalender-Adressen für Outlook (abonnieren)
- Kinder: https://mara-create1.github.io/event-kalender/ergebnisse/kalender-kinder.ics
- Kulinarik, Kultur & Freizeit: https://mara-create1.github.io/event-kalender/ergebnisse/kalender-erwachsene.ics

## Wöchentliche Übersicht
- Seit 24.12.2026: Der automatische Lauf auf GitHub startet Montag kurz nach Mitternacht (Wiener Zeit). Er schreibt `ergebnisse/wochen-tipps.md` (Top 10 der Woche und spätere Ticket-Events).
- Kurz danach (Montag 1 Uhr) legt eine geplante Claude-Aufgabe auf Maras Laptop („event-kalender-wochentipps“) daraus eine Todoist-Aufgabe für den Tag an. Ist der Laptop aus, läuft sie beim nächsten Start nach.
- Zusätzlich legt GitHub wie bisher ein „Issue“ mit allen neuen Events an (kam bei Mara aber nicht als E-Mail an).
- Komplett-Übersicht auf Knopfdruck: GitHub → Repo event-kalender → Actions → „Kalender aktualisieren“ → „Run workflow“ → Häkchen bei „Übersicht mit ALLEN kommenden Events“.
- Events mit 🎟 im Titel brauchen Ticket oder Anmeldung, 🔁 heißt: findet an mehreren Tagen statt, 👶 (nur in der Übersicht): für Babys und Kleinkinder.
