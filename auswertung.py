"""Jahresauswertung der Besuche als Excel-Datei (Aufbau wie besuche_2026.xlsx).

Je Monat ein Blatt mit den Kunden, die in diesem Monat da waren, plus ein Blatt
„Gesamt“ mit allen Kunden des Jahres. Letzte Zeile jedes Blatts ist die Summenzeile.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

MONATE = [
    "Januar", "Februar", "März", "April", "Mai", "Juni",
    "Juli", "August", "September", "Oktober", "November", "Dezember",
]
KOPF = ["Kundennummer", "Vorname", "Nachname", "Anzahl Eltern", "Anzahl Kinder", "Anzahl Besuche"]
BREITEN = [14, 20, 23, 15, 15, 16]

_SQL = """
    SELECT k.kundennummer, k.vorname, k.name, k.anzahl_erwachsene, k.anzahl_kinder,
           COUNT(*) AS besuche
    FROM besuche b JOIN kunden k ON k.id = b.kunde_id
    WHERE substr(b.besuchsdatum, 1, 4) = ? {monat}
    GROUP BY k.id
    ORDER BY k.kundennummer
"""


def jahre_mit_besuchen(con: sqlite3.Connection) -> list[int]:
    """Alle Jahre, in denen mindestens ein Besuch erfasst ist (neuestes zuerst)."""
    rows = con.execute(
        "SELECT DISTINCT substr(besuchsdatum, 1, 4) AS j FROM besuche ORDER BY j DESC"
    ).fetchall()
    return [int(r[0]) for r in rows if str(r[0]).isdigit()]


def _zeilen(con: sqlite3.Connection, jahr: int, monat: int | None) -> list[tuple]:
    if monat is None:
        return con.execute(_SQL.format(monat=""), (str(jahr),)).fetchall()
    return con.execute(
        _SQL.format(monat="AND substr(b.besuchsdatum, 6, 2) = ?"),
        (str(jahr), f"{monat:02d}"),
    ).fetchall()


def _blatt(ws, zeilen: list[tuple]) -> None:
    kopf_font = Font(bold=True, color="FFFFFF")
    kopf_fill = PatternFill("solid", fgColor="4F81BD")
    ws.append(KOPF)
    for zelle in ws[1]:
        zelle.font = kopf_font
        zelle.fill = kopf_fill
        zelle.alignment = Alignment(horizontal="center")
    summe_e = summe_k = summe_b = 0
    for nr, vorname, name, erw, kinder, besuche in zeilen:
        # 0 bleibt leer, wie in der Vorlage
        ws.append([nr, vorname, name, erw or None, kinder or None, besuche])
        summe_e += erw or 0
        summe_k += kinder or 0
        summe_b += besuche
    ws.append(["Gesamt", None, None, summe_e, summe_k, summe_b])
    for zelle in ws[ws.max_row]:
        zelle.font = Font(bold=True)
    for i, breite in enumerate(BREITEN):
        ws.column_dimensions[chr(ord("A") + i)].width = breite


def schreibe_jahresauswertung(con: sqlite3.Connection, jahr: int, pfad: str | Path) -> int:
    """Schreibt die Auswertung für `jahr` nach `pfad`. Liefert die Zahl der Besuche."""
    wb = Workbook()
    wb.remove(wb.active)
    for nummer, name in enumerate(MONATE, start=1):
        _blatt(wb.create_sheet(name), _zeilen(con, jahr, nummer))
    gesamt = _zeilen(con, jahr, None)
    _blatt(wb.create_sheet("Gesamt"), gesamt)
    wb.save(pfad)
    return sum(z[5] for z in gesamt)
