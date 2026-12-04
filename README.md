# Aufgabenstellung: Verwaltungsprogramm Kleiderkammer

## 1. Ziel und Rahmen

Es ist eine desktopbasierte Anwendung zur Pflege der Kundendaten und Besuchs­historie einer Kleiderkammer zu entwickeln. Die Software läuft lokal auf einem normalen Windows-PC, ohne Server und ohne Lizenzkosten im Betrieb.

- Programmiersprache: Python 3
- Oberfläche: PySide6
- Datenbank: SQLite (eine einzelne Datei)
- Zielgruppe: ehrenamtliche Mitarbeiterinnen und Mitarbeiter ohne IT-Hintergrund
- Verteilung: lauffähige Anwendung (bevorzugt als einzelne .exe via PyInstaller) oder klar dokumentierter Start per Python

Personenbezogene Daten werden nur lokal gespeichert. Die Anwendung selbst implementiert keine Cloud-Anbindung.

## 2. Fachliche Anforderungen

### 2.1 Stammdaten Kunde

Jeder Kunde wird genau einmal erfasst. Pflicht- und optionale Felder:

| Feld | Typ | Pflicht | Hinweis |
|---|---|---|---|
| kundennummer | Text, eindeutig | ja | Vom Anwender vergeben oder vorgeschlagen; keine Dubletten |
| name | Text | ja | Nachname |
| vorname | Text | ja | |
| telefonnummer | Text | nein | Freitext, Format nicht erzwingen |
| anzahl_erwachsene | Ganzzahl ≥ 0 | ja | Angehörige Erwachsene, Default 0 |
| anzahl_kinder | Ganzzahl ≥ 0 | ja | Angehörige Kinder, Default 0 |
| beduerftig_bis | Datum | nein | Leer = kein Ablauf hinterlegt |
| bemerkungen | Text (mehrzeilig) | nein | Freitext zur Person |

Zusätzlich intern: `id` (Integer, Primärschlüssel, autoincrement), `angelegt_am`, `geaendert_am`.

### 2.2 Besuche

Zu jedem Kunden können beliebig viele Besuche erfasst werden. Ein Besuch hat:

| Feld | Typ | Pflicht | Hinweis |
|---|---|---|---|
| besuchsdatum | Datum | ja | Default: heutiges Datum |
| bemerkungen | Text (mehrzeilig) | nein | Freitext zum einzelnen Besuch |

Zusätzlich intern: `id`, Fremdschlüssel auf den Kunden, `angelegt_am`.

Löschen eines Kunden löscht die zugehörigen Besuche mit (oder verhindert das Löschen, solange Besuche existieren – Verhalten im Dialog klar machen; empfohlen: Löschen nur nach Bestätigung inklusive Hinweis auf die Anzahl der Besuche, dann kaskadierend).

### 2.3 Bedienung

- Kundenliste mit Suche (Name, Vorname, Kundennummer, Telefon) und Sortierung.
- Filter: alle / nur aktuell bedürftige / Bedürftigkeit abgelaufen oder nicht gesetzt.
- Kundenmaske zum Anlegen, Ändern und Anzeigen.
- Besuchsliste des gewählten Kunden, chronologisch (neueste oben).
- Besuch anlegen, ändern, löschen.
- Deutlich sichtbarer Hinweis, wenn `beduerftig_bis` in der Vergangenheit liegt.
- Keine stillen Datenverluste: Schließen mit ungespeicherten Änderungen nachfragen.

## 3. Technische Vorgaben

### 3.1 Datenbank

- Eine SQLite-Datei, Pfad konfigurierbar (Standard: neben der Anwendung bzw. im Benutzerverzeichnis).
- Schema beim Start anlegen, falls nicht vorhanden (kein separates Migrations-Tool nötig, Versionierung der Schema-Version in einer kleinen Metatabelle ist erwünscht).
- Fremdschlüssel aktivieren (`PRAGMA foreign_keys = ON`).
- Zugriff ausschließlich über parametrisierte Abfragen.
- Empfohlene Tabellen: `kunden`, `besuche`, optional `meta`.

Beide Tabellen `kunden` und `besuche` enthalten ein Feld `bemerkungen` (TEXT, nullable).

### 3.2 Oberfläche (PySide6)

- Hauptfenster mit Kundenliste (QTableView oder QTableWidget) und Detailbereich.
- Dialoge oder eingebettete Formulare für Kunde und Besuch.
- Deutsche Beschriftungen, Datumsformat TT.MM.JJJJ.
- Tastaturbedienbar (Speichern, Neu, Schließen).
- Schriftgröße alltagstauglich, keine überladene Optik.

### 3.3 Datensicherung

- Button oder Menüpunkt „Datenbank sichern“: Kopie der SQLite-Datei in einen vom Anwender gewählten Ordner, Dateiname mit Zeitstempel.
- Optional: Erinnerung, wenn die letzte Sicherung älter als eine konfigurierbare Anzahl Tage ist.
- Wiederherstellen nur manuell außerhalb des Programms dokumentieren (Datei ersetzen bei geschlossener Anwendung), kein riskanter In-App-Restore nötig.

### 3.4 Auswertung

Mindestens:

- Kundenliste gefiltert exportieren (CSV, UTF-8 mit BOM, Semikolon – Excel-tauglich).
- Besuchshistorie eines Kunden oder aller Kunden in einem Zeitraum exportieren.
- Einfache Kennzahlen im Programm: Anzahl Kunden, Anzahl Besuche im gewählten Zeitraum, Summe Erwachsene/Kinder der aktuell gefilterten Kunden.

Diagramme sind nicht erforderlich.

### 3.5 Nicht-Ziele

- Keine Benutzerverwaltung und keine Passwörter in Version 1.
- Kein Netzwerk-Mehrbenutzerbetrieb (Datei darf nicht gleichzeitig von zwei Instanzen schreibend geöffnet werden; zweites Starten abfangen oder nur lesend zulassen).
- Kein Drucklayout über einfache Export-/Zwischenablage-Funktion hinaus erforderlich.
- Keine Anbindung an externe Systeme.

## 4. Qualität und Abnahme

- Start auf einem aktuellen Windows-10/11-PC ohne weitere manuelle Einrichtung (bei Auslieferung als exe).
- Anlegen, Ändern, Suchen und Löschen von Kunden und Besuchen funktioniert.
- Bemerkungen an Kunde und an Besuch werden getrennt gespeichert und angezeigt.
- Sicherung erzeugt eine öffentbare Kopie der Datenbank.
- CSV-Export öffnet in Excel mit korrekten Umlauten und Spalten.
- Keine Abstürze bei leeren Feldern, doppelter Kundennummer oder fehlender Datenbankdatei (Datei wird angelegt).
- Kurze Bedienungsnotiz (eine Markdown- oder PDF-Seite): Start, Sicherung, Bedeutung von „Bedürftig bis“.

## 5. Lieferumfang

- Quellcode mit `requirements.txt` (mindestens PySide6)
- SQLite-Schema bzw. automatische Anlage
- Build-Hinweis für PyInstaller
- Kurze README zur Installation und Datensicherung

## 6. Datenübernahme aus dem Altprogramm (mdap)

Menü **Datei → Daten aus altem Programm übernehmen…**, dann den Ordner wählen, in dem `mdap.sqlite` und/oder die Sicherungen `*.zip` des Altprogramms liegen. Die Originaldateien werden nur gelesen.

- **Stammdaten** kommen aus der neuesten Quelle (jüngstes Änderungsdatum). Im Altprogramm gelöschte Kontakte werden nicht übernommen, ebenso Kontakte, die nur in den Gruppen Vereinsmitglieder/Vorstand/ehrenamtliche Mitarbeiter stehen.
- **Besuche** werden aus allen Sicherungen zusammengeführt, weil das Altprogramm das Feld „Besuch am“ überschreibt.
- Feldzuordnung: Titel → Kundennummer, Definierbares Feld 1/2 → Erwachsene/Kinder, 3 → Bedürftig bis (`MM/JJ` = Monatsende), 4 → Besuche, Organisation → Telefon; „bedürftig weil“, Bemerkungen, „Kunde seit“ u. a. → Bemerkungen des Kunden.
- Doppelte Kundennummern erhalten einen Zusatz (`123-2`), fehlende werden als `ALT-<id>` vergeben. Nicht erkannte Angaben bleiben als Text in den Bemerkungen erhalten.
- Vorhandene Kunden und Besuche werden **ersetzt**; vorher wird automatisch `kleiderkammer_vor_uebernahme_<Zeitstempel>.db` angelegt. Ein Protokoll `uebernahme_<Zeitstempel>.txt` liegt neben der Datenbank.
