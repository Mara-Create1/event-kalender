# Event Kalender

**Beschreibung:** Sammelt jede Woche Veranstaltungen aus Websites und Newslettern und stellt sie als abonnierbare Kalender für Outlook bereit. Dazu kommt eine wöchentliche E-Mail mit allen neuen Events.

**Zielgruppe:** Mara und ihre Familie (Wien).

**Besonderheiten:**
- Läuft automatisch auf GitHub (GitHub Actions), jeden Montag früh. Der Rechner muss dafür nicht an sein.
- Das Repo ist **öffentlich**, damit Outlook die Kalenderdateien abonnieren kann. Darum: keine E-Mail-Adressen, Passwörter oder anderen privaten Daten ins Repo.
- Quellen, Bezirke und Kategorien stehen in `docs/NOTIZEN.md` und oben in `scripts/kalender.py`.
- Fertige Kalender liegen in `ergebnisse/` (`kalender-*.ics`), der Datenstand in `ergebnisse/events.json`.
- Lokal testen: `python scripts/kalender.py` (Python liegt unter `%LOCALAPPDATA%\Programs\Python\Python312-arm64`).
