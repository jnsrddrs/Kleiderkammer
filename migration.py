"""Datenübernahme aus dem Altprogramm (mdap-Adressverwaltung).

Quelle ist ein Ordner mit der Datei ``mdap.sqlite`` und/oder Sicherungen
``*.zip``, die jeweils eine ``mdap.sqlite`` enthalten.

- Stammdaten: aus der neuesten Quelle (nach jüngstem Änderungsdatum).
- Besuche: Vereinigung aller Quellen, weil das Altprogramm das Besuchsfeld
  überschreibt und ältere Sicherungen Besuche enthalten, die später fehlen.
- Kontakte, die in der neuesten Quelle gelöscht sind, werden nicht übernommen.

Feldbelegung im Altprogramm (laut pref.ini):
    title        Kundennummer
    definably1   Erwachsene
    definably2   Kinder
    definably3   Bedürftigkeit bis (meist MM/JJ)
    definably4   Besuch am (kommagetrennte Daten)
    definably6   bedürftig weil
    definably7/8 Bemerkungen
    definably9   Kunde seit
    organisation Telefonnummer (zweckentfremdet)
"""

from __future__ import annotations

import calendar
import re
import sqlite3
import zipfile
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

# Kontakte, die nur in diesen Gruppen stehen, sind keine Kunden.
NICHT_KUNDEN_GRUPPEN = {"Vereinsmitglieder", "Vorstand", "ehrenamtliche Mitarbeiter"}

_DATUM = re.compile(r"(?<!\d)(\d{1,2})\s*\.\s*(\d{1,2})\s*\.\s*(\d{4}|\d{2})(?!\d)")
_MONAT = re.compile(r"(?<!\d)(\d{1,2})\s*/\s*(\d{4}|\d{2})(?!\d)")
_TELEFON = re.compile(r"[\d\s/+()\-]+")


@dataclass
class Quelle:
    name: str
    stand: str  # jüngstes "modified" der Kontakte
    kontakte: dict[int, sqlite3.Row]
    gruppen: dict[int, set[str]]


@dataclass
class Kunde:
    alt_id: int
    kundennummer: str
    name: str
    vorname: str
    telefonnummer: str | None
    anzahl_erwachsene: int
    anzahl_kinder: int
    beduerftig_bis: str | None
    bemerkungen: str | None
    angelegt_am: str
    geaendert_am: str
    besuche: list[str] = field(default_factory=list)


@dataclass
class Ergebnis:
    quellen: list[Quelle]
    kunden: list[Kunde]
    hinweise: list[str]
    uebersprungen: int

    @property
    def anzahl_besuche(self) -> int:
        return sum(len(k.besuche) for k in self.kunden)


def _txt(value) -> str:
    return str(value).strip() if value is not None else ""


def _jahr(text: str) -> int:
    j = int(text)
    return 2000 + j if j < 100 else j


def _plausibel(d: date) -> bool:
    return 2000 <= d.year <= date.today().year + 5


def parse_besuche(raw: str) -> tuple[list[date], str]:
    """Liefert erkannte Besuchsdaten und den nicht erkannten Rest."""
    daten = []
    ungueltig = []
    for m in _DATUM.finditer(raw):
        try:
            d = date(_jahr(m.group(3)), int(m.group(2)), int(m.group(1)))
        except ValueError:
            d = None
        # Besuche in der Zukunft sind Tippfehler
        if d and 2000 <= d.year and d <= date.today():
            daten.append(d)
        else:
            ungueltig.append(m.group(0))
    rest = _DATUM.sub("", raw)
    rest = rest.strip(" ,;") if re.search(r"[^\s,;.]", rest) else ""
    return daten, ", ".join(ungueltig + ([rest] if rest else []))


def parse_bis(raw: str) -> tuple[date | None, bool]:
    """Liefert das späteste erkannte Datum und ob der Text vollständig erkannt wurde."""
    kandidaten = []
    for m in _DATUM.finditer(raw):
        try:
            kandidaten.append(date(_jahr(m.group(3)), int(m.group(2)), int(m.group(1))))
        except ValueError:
            pass
    rest = _DATUM.sub("", raw)
    for m in _MONAT.finditer(rest):
        monat, jahr = int(m.group(1)), _jahr(m.group(2))
        if 1 <= monat <= 12:
            kandidaten.append(date(jahr, monat, calendar.monthrange(jahr, monat)[1]))
    rest = _MONAT.sub("", rest)
    kandidaten = [d for d in kandidaten if _plausibel(d)]
    vollstaendig = bool(kandidaten) and not re.search(r"[^\s,;./]", rest)
    return (max(kandidaten) if kandidaten else None), vollstaendig


def _anzahl(raw: str) -> tuple[int, bool]:
    if raw.isdigit():
        return int(raw), True
    m = re.match(r"\d+", raw)
    return (int(m.group()) if m else 0), False


def _lade_db(daten: bytes, name: str) -> Quelle:
    con = sqlite3.connect(":memory:")
    con.deserialize(daten)
    con.row_factory = sqlite3.Row
    try:
        kontakte = {r["id"]: r for r in con.execute("SELECT * FROM contacts")}
        gruppen: dict[int, set[str]] = {}
        for r in con.execute(
            "SELECT cg.contact_id, g.name FROM contact2group cg JOIN groups g ON g.id = cg.group_id"
        ):
            gruppen.setdefault(r[0], set()).add(r[1])
        stand = con.execute("SELECT MAX(modified) FROM contacts").fetchone()[0] or ""
    finally:
        con.close()
    return Quelle(name, stand, kontakte, gruppen)


def lade_quellen(ordner: Path) -> list[Quelle]:
    """Liest alle mdap-Datenbanken im Ordner, älteste zuerst. Originale bleiben unverändert."""
    quellen = []
    for pfad in sorted(ordner.glob("*.zip")):
        try:
            with zipfile.ZipFile(pfad) as zf:
                namen = [n for n in zf.namelist() if n.lower().endswith("mdap.sqlite")]
                if namen:
                    quellen.append(_lade_db(zf.read(namen[0]), pfad.name))
        except (zipfile.BadZipFile, sqlite3.DatabaseError):
            continue
    db = ordner / "mdap.sqlite"
    if db.is_file():
        quellen.append(_lade_db(db.read_bytes(), db.name))
    quellen.sort(key=lambda q: q.stand)
    return quellen


def _gleiche_person(a: sqlite3.Row, b: sqlite3.Row) -> bool:
    return (_txt(a["lastname"]).lower(), _txt(a["firstname"]).lower()) == (
        _txt(b["lastname"]).lower(),
        _txt(b["firstname"]).lower(),
    )


def _de(d: date) -> str:
    return d.strftime("%d.%m.%Y")


def baue_import(ordner: Path) -> Ergebnis:
    quellen = lade_quellen(ordner)
    if not quellen:
        raise FileNotFoundError(
            f"Im Ordner {ordner} wurde keine mdap.sqlite und keine Sicherung (*.zip) gefunden."
        )
    neueste = quellen[-1]
    hinweise: list[str] = []
    kunden: list[Kunde] = []
    vergeben: set[str] = set()
    uebersprungen = 0

    for alt_id in sorted(neueste.kontakte):
        k = neueste.kontakte[alt_id]
        g = neueste.gruppen.get(alt_id, set())
        if g and g <= NICHT_KUNDEN_GRUPPEN:
            uebersprungen += 1
            continue

        name, vorname = _txt(k["lastname"]), _txt(k["firstname"])
        person = f"{vorname} {name}".strip() or f"Alt-ID {alt_id}"
        notizen: list[str] = []

        # Kundennummer: eindeutig machen
        nr = _txt(k["title"])
        if not nr:
            nr = f"ALT-{alt_id}"
            hinweise.append(f"{person}: keine Kundennummer, vergeben: {nr}")
            notizen.append("Im Altprogramm ohne Kundennummer erfasst.")
        if nr in vergeben:
            n = 2
            while f"{nr}-{n}" in vergeben:
                n += 1
            hinweise.append(f"{person}: Kundennummer {nr} doppelt, vergeben: {nr}-{n}")
            notizen.append(f"Kundennummer {nr} war im Altprogramm doppelt vergeben.")
            nr = f"{nr}-{n}"
        vergeben.add(nr)

        if not name and not vorname:
            hinweise.append(f"{nr}: weder Name noch Vorname vorhanden")

        # Telefon: phone, mobil, sonst "organisation" (dort steht meist die Nummer)
        telefone = [_txt(k["phone"]), _txt(k["mobil"])]
        org = _txt(k["organisation"])
        if org and _TELEFON.fullmatch(org):
            telefone.append(org)
        elif org:
            notizen.append(f"Organisation: {org}")
        telefon = " / ".join(t for t in telefone if t) or None

        erw_raw, kind_raw = _txt(k["definably1"]), _txt(k["definably2"])
        erwachsene, ok_e = _anzahl(erw_raw) if erw_raw else (0, True)
        kinder, ok_k = _anzahl(kind_raw) if kind_raw else (0, True)
        if not ok_e:
            notizen.append(f"Erwachsene (Altdaten): {erw_raw}")
        if not ok_k:
            notizen.append(f"Kinder (Altdaten): {kind_raw}")

        bis_raw = _txt(k["definably3"])
        bis, ok_bis = parse_bis(bis_raw) if bis_raw else (None, True)
        if not ok_bis:
            notizen.append(f"Bedürftigkeit bis (Altdaten): {bis_raw}")
            if bis is None:
                hinweise.append(f"{nr} {person}: „Bedürftigkeit bis“ nicht erkannt: {bis_raw}")

        # Besuche aus allen Quellen sammeln (nur gleiche ID und gleiche Person)
        besuche: set[date] = set()
        for q in quellen:
            alt = q.kontakte.get(alt_id)
            if alt is None or not _gleiche_person(alt, k):
                continue
            daten, rest = parse_besuche(_txt(alt["definably4"]))
            besuche.update(daten)
            if rest and q is neueste:
                notizen.append(f"Besuche (nicht erkannt): {rest}")
                hinweise.append(f"{nr} {person}: Besuchsangabe nicht erkannt: {rest}")

        for spalte, label in (
            ("definably6", "Bedürftig weil"),
            ("definably7", "Bemerkungen"),
            ("definably8", "Bemerkungen"),
            ("definably5", "Sonstiges"),
            ("definably9", "Kunde seit"),
            ("definably10", "Sonstiges"),
            ("salutation", "Anrede"),
            ("mail", "E-Mail"),
            ("fax", "Fax"),
            ("web", "Internet"),
        ):
            wert = _txt(k[spalte])
            if wert:
                notizen.append(f"{label}: {wert}")
        if _txt(k["birthday"]):
            notizen.append(f"Geburtstag: {_txt(k['birthday'])[:10]}")
        for prefix, label in (("", "Adresse"), ("work_", "Adresse (Arbeit)")):
            adresse = ", ".join(
                t for t in (_txt(k[f"{prefix}street"]), _txt(k[f"{prefix}postcode"]), _txt(k[f"{prefix}city"])) if t
            )
            if adresse:
                notizen.append(f"{label}: {adresse}")
        if _txt(k["country"]):
            notizen.append(f"Land: {_txt(k['country'])}")
        if _txt(k["memo"]):
            notizen.append(_txt(k["memo"]))

        kunden.append(
            Kunde(
                alt_id=alt_id,
                kundennummer=nr,
                name=name,
                vorname=vorname,
                telefonnummer=telefon,
                anzahl_erwachsene=erwachsene,
                anzahl_kinder=kinder,
                beduerftig_bis=bis.isoformat() if bis else None,
                bemerkungen="\n".join(notizen) or None,
                angelegt_am=_txt(k["created"])[:19],
                geaendert_am=_txt(k["modified"])[:19],
                besuche=sorted(d.isoformat() for d in besuche),
            )
        )

    return Ergebnis(quellen, kunden, hinweise, uebersprungen)


def schreibe_import(con: sqlite3.Connection, ergebnis: Ergebnis, jetzt: str) -> None:
    """Ersetzt alle Kunden und Besuche. Commit/Rollback übernimmt der Aufrufer."""
    con.execute("DELETE FROM besuche")
    con.execute("DELETE FROM kunden")
    for k in ergebnis.kunden:
        cur = con.execute(
            """
            INSERT INTO kunden(kundennummer, name, vorname, telefonnummer,
                anzahl_erwachsene, anzahl_kinder, beduerftig_bis, bemerkungen,
                angelegt_am, geaendert_am)
            VALUES (?,?,?,?,?,?,?,?,?,?)
            """,
            (
                k.kundennummer, k.name, k.vorname, k.telefonnummer,
                k.anzahl_erwachsene, k.anzahl_kinder, k.beduerftig_bis, k.bemerkungen,
                k.angelegt_am or jetzt, k.geaendert_am or jetzt,
            ),
        )
        con.executemany(
            "INSERT INTO besuche(kunde_id, besuchsdatum, bemerkungen, angelegt_am) VALUES (?,?,NULL,?)",
            [(cur.lastrowid, d, jetzt) for d in k.besuche],
        )
    con.execute(
        "INSERT OR REPLACE INTO meta(key, value) VALUES ('migration', ?)",
        (f"{jetzt}; Quelle: {ergebnis.quellen[-1].name}; {len(ergebnis.quellen)} Dateien",),
    )


def protokoll(ergebnis: Ergebnis) -> str:
    zeilen = [
        "Datenübernahme aus dem Altprogramm",
        f"Quellen ({len(ergebnis.quellen)}): " + ", ".join(q.name for q in ergebnis.quellen),
        f"Stammdaten aus: {ergebnis.quellen[-1].name} (Stand {ergebnis.quellen[-1].stand})",
        f"Kunden: {len(ergebnis.kunden)}",
        f"Besuche: {ergebnis.anzahl_besuche}",
        f"Übersprungen (nur Verein/Vorstand/Ehrenamt): {ergebnis.uebersprungen}",
        "",
        f"Hinweise ({len(ergebnis.hinweise)}):",
        *ergebnis.hinweise,
    ]
    return "\n".join(zeilen)
