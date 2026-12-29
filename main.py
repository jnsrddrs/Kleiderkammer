#!/usr/bin/env python3
"""Kleiderkammer – lokale Kunden- und Besuchsverwaltung."""

from __future__ import annotations

import csv
import shutil
import sqlite3
import sys
from datetime import date, datetime
from pathlib import Path

VERSION = "1.5.0"

from PySide6.QtCore import QDate, QEvent, Qt
from PySide6.QtGui import QAction, QColor, QFont, QGuiApplication, QIcon, QTextCharFormat
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

import auswertung
import migration

APP_DIR = Path.home() / "Kleiderkammer"
APP_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = APP_DIR / "kleiderkammer.db"


def resource_path(name: str) -> Path:
    """Pfad zu einer mitgelieferten Datei (im Entwicklungsordner oder im PyInstaller-Paket)."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / name


def connect() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def init_db() -> None:
    with connect() as con:
        con.executescript(
            """
            CREATE TABLE IF NOT EXISTS meta (
                key TEXT PRIMARY KEY,
                value TEXT
            );
            CREATE TABLE IF NOT EXISTS kunden (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                kundennummer TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                vorname TEXT NOT NULL,
                telefonnummer TEXT,
                anzahl_erwachsene INTEGER NOT NULL DEFAULT 0,
                anzahl_kinder INTEGER NOT NULL DEFAULT 0,
                beduerftig_bis TEXT,
                bemerkungen TEXT,
                angelegt_am TEXT NOT NULL,
                geaendert_am TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS besuche (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                kunde_id INTEGER NOT NULL REFERENCES kunden(id) ON DELETE CASCADE,
                besuchsdatum TEXT NOT NULL,
                bemerkungen TEXT,
                angelegt_am TEXT NOT NULL
            );
            """
        )
        con.execute(
            "INSERT OR IGNORE INTO meta(key, value) VALUES ('schema', '1')"
        )


def naechste_kundennummer(con: sqlite3.Connection) -> str:
    """Vorschlag für eine neue Kundennummer, vierstellig wenn möglich.

    1. Kleinste freie vierstellige Nummer (1000-9999). Nummern gelöschter Kunden
       werden damit wieder vergeben.
    2. Sind alle 9000 vierstelligen Nummern vergeben, die höchste rein numerische
       Nummer + 1 (dann fünfstellig).
    """
    vergeben = {
        int(r[0])
        for r in con.execute(
            "SELECT kundennummer FROM kunden WHERE kundennummer GLOB '[1-9][0-9][0-9][0-9]'"
        )
    }
    for nummer in range(1000, 10000):
        if nummer not in vergeben:
            return str(nummer)
    hoechste = con.execute(
        "SELECT MAX(CAST(kundennummer AS INTEGER)) FROM kunden "
        "WHERE kundennummer <> '' AND kundennummer NOT GLOB '*[^0-9]*'"
    ).fetchone()[0]
    return str(hoechste + 1)


def today_iso() -> str:
    return date.today().isoformat()


def now_iso() -> str:
    return datetime.now().replace(microsecond=0).isoformat(sep=" ")


def iso_to_de(value: str | None) -> str:
    if not value:
        return ""
    try:
        return datetime.strptime(value[:10], "%Y-%m-%d").strftime("%d.%m.%Y")
    except ValueError:
        return value


class OptionalDateEdit(QDateEdit):
    """Datumsfeld mit Kalender, das leer sein darf (leer = frühestes Datum, 01.01.1900).

    Ist das Feld leer, öffnet der Kalender im aktuellen Monat statt im Jahr 1900
    und hebt den heutigen Tag hervor. Der Wert bleibt dabei unverändert.
    """

    LEER = QDate(1900, 1, 1)

    def __init__(self, special_text: str, parent=None):
        super().__init__(parent)
        self.setCalendarPopup(True)
        self.setDisplayFormat("dd.MM.yyyy")
        self.setSpecialValueText(special_text)
        self.setMinimumDate(self.LEER)
        kalender = self.calendarWidget()
        heute = QTextCharFormat()
        heute.setFontWeight(QFont.Bold)
        heute.setBackground(QColor("#ffe08a"))
        kalender.setDateTextFormat(QDate.currentDate(), heute)
        kalender.installEventFilter(self)

    def eventFilter(self, obj, event):
        if (
            obj is self.calendarWidget()
            and event.type() == QEvent.Show
            and self.date() == self.LEER
        ):
            heute = QDate.currentDate()
            obj.setCurrentPage(heute.year(), heute.month())
        return super().eventFilter(obj, event)


class KundeDialog(QDialog):
    def __init__(self, parent=None, data: dict | None = None, vorschlag_nr: str = ""):
        super().__init__(parent)
        self.setWindowTitle("Kunde" if data else "Neuer Kunde")
        bildschirm = QGuiApplication.primaryScreen()
        hoehe = min(960, int(bildschirm.availableGeometry().height() * 0.92)) if bildschirm else 760
        self.resize(640, hoehe)
        self.nr = QLineEdit()
        self.besuch = OptionalDateEdit("kein Besuch")
        self.besuch.setDate(QDate.currentDate())  # Standard: heute; 1900 = kein Besuch
        self.name = QLineEdit()
        self.vorname = QLineEdit()
        self.telefon = QLineEdit()
        self.erwachsene = QSpinBox()
        self.erwachsene.setRange(0, 99)
        self.kinder = QSpinBox()
        self.kinder.setRange(0, 99)
        self.bis = OptionalDateEdit("kein Datum")
        self.bis.setDate(OptionalDateEdit.LEER)
        self.bemerkungen = QTextEdit()
        self.bemerkungen.setMinimumHeight(120)  # wächst mit dem Dialog (siehe resize oben)
        self.bemerkungen.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        form.addRow("Kundennummer*", self.nr)
        form.addRow("Name*", self.name)
        form.addRow("Vorname*", self.vorname)
        form.addRow("Telefon", self.telefon)
        form.addRow("Angehörige Erwachsene*", self.erwachsene)
        form.addRow("Angehörige Kinder*", self.kinder)
        form.addRow("Berechtigt bis", self.bis)
        form.addRow("Bemerkungen", self.bemerkungen)
        form.addRow("Besuch am", self.besuch)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText("Speichern")
        buttons.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        # Schrift in diesem Dialog durchgehend fett (Lesbarkeit)
        self.setStyleSheet(
            "QLabel, QLineEdit, QTextEdit, QSpinBox, QDateEdit, QComboBox { font-weight: bold; }"
        )
        hinweis = (
            "Leeres Datum bei „Berechtigt bis“ = kein Ablauf hinterlegt.\n"
            "Beim Speichern wird ein Besuch zum Datum „Besuch am“ angelegt (vorbelegt: heute). "
            "Für „kein Besuch“ das Datum auf das früheste Datum stellen."
        )
        hint = QLabel(hinweis)
        hint.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.addLayout(form, 1)
        layout.addWidget(hint)
        layout.addWidget(buttons)
        if data:
            self.nr.setText(data["kundennummer"])
            self.name.setText(data["name"])
            self.vorname.setText(data["vorname"])
            self.telefon.setText(data["telefonnummer"] or "")
            self.erwachsene.setValue(data["anzahl_erwachsene"] or 0)
            self.kinder.setValue(data["anzahl_kinder"] or 0)
            if data["beduerftig_bis"]:
                y, m, d = map(int, data["beduerftig_bis"][:10].split("-"))
                self.bis.setDate(QDate(y, m, d))
            self.bemerkungen.setPlainText(data["bemerkungen"] or "")
        elif vorschlag_nr:
            self.nr.setText(vorschlag_nr)
            self.nr.selectAll()

    def values(self) -> dict:
        bis = self.bis.date()
        bis_iso = None if bis == QDate(1900, 1, 1) else bis.toString("yyyy-MM-dd")
        besuch = self.besuch.date()
        besuch_iso = None if besuch == QDate(1900, 1, 1) else besuch.toString("yyyy-MM-dd")
        return {
            "besuchsdatum": besuch_iso,
            "kundennummer": self.nr.text().strip(),
            "name": self.name.text().strip(),
            "vorname": self.vorname.text().strip(),
            "telefonnummer": self.telefon.text().strip() or None,
            "anzahl_erwachsene": self.erwachsene.value(),
            "anzahl_kinder": self.kinder.value(),
            "beduerftig_bis": bis_iso,
            "bemerkungen": self.bemerkungen.toPlainText().strip() or None,
        }


class BesuchDialog(QDialog):
    def __init__(self, parent=None, data: dict | None = None):
        super().__init__(parent)
        self.setWindowTitle("Besuch")
        self.resize(560, 460)
        self.datum = QDateEdit()
        self.datum.setCalendarPopup(True)
        self.datum.setDisplayFormat("dd.MM.yyyy")
        self.datum.setDate(QDate.currentDate())
        self.bemerkungen = QTextEdit()
        self.bemerkungen.setMinimumHeight(220)
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        form.addRow("Besuchsdatum*", self.datum)
        form.addRow("Bemerkungen", self.bemerkungen)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText("Speichern")
        buttons.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)
        if data:
            y, m, d = map(int, data["besuchsdatum"][:10].split("-"))
            self.datum.setDate(QDate(y, m, d))
            self.bemerkungen.setPlainText(data["bemerkungen"] or "")

    def values(self) -> dict:
        return {
            "besuchsdatum": self.datum.date().toString("yyyy-MM-dd"),
            "bemerkungen": self.bemerkungen.toPlainText().strip() or None,
        }


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Kleiderkammer")
        self.resize(1100, 680)
        self.current_id: int | None = None
        self._build_menu()
        self._build_ui()
        self.reload_kunden()

    def _build_menu(self):
        datei = self.menuBar().addMenu("Datei")
        sichern = QAction("Datenbank sichern…", self)
        sichern.triggered.connect(self.backup)
        datei.addAction(sichern)
        export_k = QAction("Kunden exportieren (CSV)…", self)
        export_k.triggered.connect(self.export_kunden)
        datei.addAction(export_k)
        export_b = QAction("Besuche exportieren (CSV)…", self)
        export_b.triggered.connect(self.export_besuche)
        datei.addAction(export_b)
        jahr = QAction("Jahresauswertung (Excel)…", self)
        jahr.triggered.connect(self.export_jahresauswertung)
        datei.addAction(jahr)
        datei.addSeparator()
        uebernahme = QAction("Daten aus altem Programm übernehmen…", self)
        uebernahme.triggered.connect(self.migrate)
        datei.addAction(uebernahme)
        datei.addSeparator()
        quit_action = QAction("Beenden", self)
        quit_action.triggered.connect(self.close)
        datei.addAction(quit_action)
        hilfe = self.menuBar().addMenu("Hilfe")
        info = QAction("Über / Bedienung", self)
        info.triggered.connect(self.about)
        hilfe.addAction(info)
        hilfe.addSeparator()
        version = QAction(f"Version {VERSION}", self)
        version.triggered.connect(self.show_version)
        hilfe.addAction(version)
        lizenz = QAction("Lizenz (MIT)", self)
        lizenz.triggered.connect(self.show_license)
        hilfe.addAction(lizenz)

    def _build_ui(self):
        search_row = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Suche Kundennummer oder Nachname")
        self.search.textChanged.connect(self.reload_kunden)
        self.search.returnPressed.connect(self.on_search_enter)
        self.filter = QComboBox()
        self.filter.addItems(["Alle", "Aktuell berechtigt", "Abgelaufen oder ohne Datum"])
        self.filter.currentIndexChanged.connect(self.reload_kunden)
        neu = QPushButton("Neuer Kunde")
        neu.clicked.connect(self.new_kunde)
        bearbeiten = QPushButton("Kunde bearbeiten")
        bearbeiten.clicked.connect(self.edit_kunde)
        loeschen = QPushButton("Kunde löschen")
        loeschen.clicked.connect(self.delete_kunde)
        search_row.addWidget(self.search, 1)
        search_row.addWidget(self.filter)
        # Buttons in eigener Zeile, damit das Suchfeld nicht zusammengedrückt wird
        kunde_btns = QHBoxLayout()
        kunde_btns.addWidget(neu)
        kunde_btns.addWidget(bearbeiten)
        kunde_btns.addWidget(loeschen)
        kunde_btns.addStretch()

        self.kunden = QTableWidget(0, 7)
        self.kunden.setHorizontalHeaderLabels(
            ["Nr.", "Name", "Vorname", "Telefon", "Erw.", "Kinder", "Berechtigt bis"]
        )
        self.kunden.setSelectionBehavior(QTableWidget.SelectRows)
        self.kunden.setSelectionMode(QTableWidget.SingleSelection)
        self.kunden.setEditTriggers(QTableWidget.NoEditTriggers)
        self.kunden.verticalHeader().setVisible(False)
        self.kunden.itemSelectionChanged.connect(self.on_kunde_selected)
        self.kunden.cellDoubleClicked.connect(self.on_kunde_doppelklick)
        self.kunden.horizontalHeader().setStretchLastSection(True)

        self.detail = QLabel("Kein Kunde ausgewählt.")
        self.detail.setWordWrap(True)
        self.detail.setTextInteractionFlags(Qt.TextSelectableByMouse)

        besuch_btns = QHBoxLayout()
        b_neu = QPushButton("Besuch anlegen")
        b_neu.clicked.connect(self.new_besuch)
        b_edit = QPushButton("Besuch bearbeiten")
        b_edit.clicked.connect(self.edit_besuch)
        b_del = QPushButton("Besuch löschen")
        b_del.clicked.connect(self.delete_besuch)
        besuch_btns.addWidget(b_neu)
        besuch_btns.addWidget(b_edit)
        besuch_btns.addWidget(b_del)
        besuch_btns.addStretch()

        self.besuche = QTableWidget(0, 2)
        self.besuche.setHorizontalHeaderLabels(["Datum", "Bemerkungen"])
        self.besuche.setSelectionBehavior(QTableWidget.SelectRows)
        self.besuche.setSelectionMode(QTableWidget.SingleSelection)
        self.besuche.setEditTriggers(QTableWidget.NoEditTriggers)
        self.besuche.verticalHeader().setVisible(False)
        self.besuche.horizontalHeader().setStretchLastSection(True)

        self.stats = QLabel("")
        right = QWidget()
        rv = QVBoxLayout(right)
        rv.addWidget(self.detail)
        rv.addLayout(besuch_btns)
        rv.addWidget(self.besuche, 1)
        rv.addWidget(self.stats)

        splitter = QSplitter()
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.addLayout(search_row)
        lv.addLayout(kunde_btns)
        lv.addWidget(self.kunden)
        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        self.setCentralWidget(splitter)
        self.statusBar().showMessage(f"Datenbank: {DB_PATH}")

    def reload_kunden(self):
        text = f"%{self.search.text().strip()}%"
        mode = self.filter.currentIndex()
        sql = """
            SELECT * FROM kunden
            WHERE (name LIKE ? OR kundennummer LIKE ?)
        """
        params: list = [text, text]
        if mode == 1:
            sql += " AND beduerftig_bis IS NOT NULL AND beduerftig_bis >= ?"
            params.append(today_iso())
        elif mode == 2:
            sql += " AND (beduerftig_bis IS NULL OR beduerftig_bis < ?)"
            params.append(today_iso())
        sql += " ORDER BY name, vorname"
        selected = self.current_id
        with connect() as con:
            rows = con.execute(sql, params).fetchall()
            sum_e = con.execute(
                "SELECT COUNT(*) FROM kunden"
            ).fetchone()
        self.kunden.setRowCount(len(rows))
        self._ids = []
        for i, row in enumerate(rows):
            self._ids.append(row["id"])
            values = [
                row["kundennummer"],
                row["name"],
                row["vorname"],
                row["telefonnummer"] or "",
                str(row["anzahl_erwachsene"]),
                str(row["anzahl_kinder"]),
                iso_to_de(row["beduerftig_bis"]),
            ]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                if row["beduerftig_bis"] and row["beduerftig_bis"] < today_iso():
                    # abgelaufen: dunkelrot UND fett, damit es nicht nur an der Farbe hängt
                    item.setForeground(QColor("#9b0000"))
                    schrift = QFont(item.font())
                    schrift.setBold(True)
                    item.setFont(schrift)
                self.kunden.setItem(i, col, item)
        self.kunden.resizeColumnsToContents()
        self.stats.setText(
            f"Kunden gesamt: {sum_e[0]}    |    Angezeigte: {len(rows)}"
        )
        if selected in self._ids:
            self.kunden.selectRow(self._ids.index(selected))
        elif rows:
            self.kunden.selectRow(0)
        else:
            self.current_id = None
            self.detail.setText("Keine Kunden.")
            self.besuche.setRowCount(0)

    def on_search_enter(self):
        if not self.search.text().strip() or self.kunden.rowCount() != 1:
            return
        self.kunden.selectRow(0)
        self.edit_kunde()
        self.search.setFocus()
        self.search.selectAll()

    def on_kunde_doppelklick(self, row: int, _column: int):
        self.kunden.selectRow(row)
        self.edit_kunde()

    def selected_kunde_id(self) -> int | None:
        row = self.kunden.currentRow()
        if row < 0 or row >= len(getattr(self, "_ids", [])):
            return None
        return self._ids[row]

    def on_kunde_selected(self):
        kid = self.selected_kunde_id()
        self.current_id = kid
        if kid is None:
            return
        with connect() as con:
            row = con.execute("SELECT * FROM kunden WHERE id = ?", (kid,)).fetchone()
            visits = con.execute(
                "SELECT * FROM besuche WHERE kunde_id = ? ORDER BY besuchsdatum DESC, id DESC",
                (kid,),
            ).fetchall()
        ablauf = iso_to_de(row["beduerftig_bis"]) or "kein Datum"
        warn = ""
        if row["beduerftig_bis"] and row["beduerftig_bis"] < today_iso():
            warn = "\nHinweis: Berechtigung ist abgelaufen."
        self.detail.setText(
            f"{row['vorname']} {row['name']}  ({row['kundennummer']})\n"
            f"Telefon: {row['telefonnummer'] or '–'}\n"
            f"Angehörige: {row['anzahl_erwachsene']} Erwachsene, {row['anzahl_kinder']} Kinder\n"
            f"Berechtigt bis: {ablauf}{warn}\n"
            f"Bemerkungen: {row['bemerkungen'] or '–'}"
        )
        self._visit_ids = [v["id"] for v in visits]
        self.besuche.setRowCount(len(visits))
        for i, v in enumerate(visits):
            self.besuche.setItem(i, 0, QTableWidgetItem(iso_to_de(v["besuchsdatum"])))
            self.besuche.setItem(i, 1, QTableWidgetItem(v["bemerkungen"] or ""))
        self.besuche.resizeColumnsToContents()

    def new_kunde(self):
        with connect() as con:
            vorschlag = naechste_kundennummer(con)
        dlg = KundeDialog(self, vorschlag_nr=vorschlag)
        if dlg.exec() != QDialog.Accepted:
            return
        data = dlg.values()
        if not data["kundennummer"] or not data["name"] or not data["vorname"]:
            QMessageBox.warning(self, "Hinweis", "Kundennummer, Name und Vorname sind Pflicht.")
            return
        try:
            with connect() as con:
                cur = con.execute(
                    """
                    INSERT INTO kunden(kundennummer, name, vorname, telefonnummer,
                        anzahl_erwachsene, anzahl_kinder, beduerftig_bis, bemerkungen,
                        angelegt_am, geaendert_am)
                    VALUES (?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        data["kundennummer"], data["name"], data["vorname"], data["telefonnummer"],
                        data["anzahl_erwachsene"], data["anzahl_kinder"], data["beduerftig_bis"],
                        data["bemerkungen"], now_iso(), now_iso(),
                    ),
                )
                self.current_id = cur.lastrowid
                if data["besuchsdatum"]:
                    con.execute(
                        "INSERT INTO besuche(kunde_id, besuchsdatum, bemerkungen, angelegt_am) "
                        "VALUES (?,?,?,?)",
                        (self.current_id, data["besuchsdatum"], None, now_iso()),
                    )
        except sqlite3.IntegrityError:
            QMessageBox.warning(self, "Hinweis", "Diese Kundennummer existiert bereits.")
            return
        self.reload_kunden()
        self.on_kunde_selected()
        if data["besuchsdatum"]:
            self.statusBar().showMessage(
                f"Kunde angelegt, Besuch am {iso_to_de(data['besuchsdatum'])} angelegt.", 8000
            )

    def edit_kunde(self):
        kid = self.selected_kunde_id()
        if kid is None:
            return
        with connect() as con:
            row = con.execute("SELECT * FROM kunden WHERE id = ?", (kid,)).fetchone()
        dlg = KundeDialog(self, dict(row))
        if dlg.exec() != QDialog.Accepted:
            return
        data = dlg.values()
        if not data["kundennummer"] or not data["name"] or not data["vorname"]:
            QMessageBox.warning(self, "Hinweis", "Kundennummer, Name und Vorname sind Pflicht.")
            return
        besuch = data["besuchsdatum"]
        if besuch:
            with connect() as con:
                schon_da = con.execute(
                    "SELECT 1 FROM besuche WHERE kunde_id=? AND substr(besuchsdatum,1,10)=?",
                    (kid, besuch),
                ).fetchone()
            if schon_da and QMessageBox.question(
                self, "Besuch bereits erfasst",
                f"Für den {iso_to_de(besuch)} ist schon ein Besuch erfasst.\n"
                "Trotzdem einen weiteren Besuch anlegen?",
            ) != QMessageBox.Yes:
                besuch = None
        try:
            with connect() as con:
                con.execute(
                    """
                    UPDATE kunden SET kundennummer=?, name=?, vorname=?, telefonnummer=?,
                        anzahl_erwachsene=?, anzahl_kinder=?, beduerftig_bis=?, bemerkungen=?,
                        geaendert_am=?
                    WHERE id=?
                    """,
                    (
                        data["kundennummer"], data["name"], data["vorname"], data["telefonnummer"],
                        data["anzahl_erwachsene"], data["anzahl_kinder"], data["beduerftig_bis"],
                        data["bemerkungen"], now_iso(), kid,
                    ),
                )
                if besuch:
                    con.execute(
                        "INSERT INTO besuche(kunde_id, besuchsdatum, bemerkungen, angelegt_am) "
                        "VALUES (?,?,?,?)",
                        (kid, besuch, None, now_iso()),
                    )
        except sqlite3.IntegrityError:
            QMessageBox.warning(self, "Hinweis", "Diese Kundennummer existiert bereits.")
            return
        self.current_id = kid
        self.reload_kunden()
        self.on_kunde_selected()
        if besuch:
            self.statusBar().showMessage(f"Besuch am {iso_to_de(besuch)} angelegt.", 8000)

    def delete_kunde(self):
        kid = self.selected_kunde_id()
        if kid is None:
            return
        with connect() as con:
            n = con.execute("SELECT COUNT(*) FROM besuche WHERE kunde_id=?", (kid,)).fetchone()[0]
        if QMessageBox.question(
            self, "Kunde löschen", f"Kunde und {n} Besuch(e) wirklich löschen?"
        ) != QMessageBox.Yes:
            return
        with connect() as con:
            con.execute("DELETE FROM kunden WHERE id=?", (kid,))
        self.current_id = None
        self.reload_kunden()

    def new_besuch(self):
        kid = self.selected_kunde_id()
        if kid is None:
            QMessageBox.information(self, "Hinweis", "Bitte zuerst einen Kunden auswählen.")
            return
        self._besuch_anlegen(kid)

    def _besuch_anlegen(self, kid: int):
        dlg = BesuchDialog(self)
        if dlg.exec() != QDialog.Accepted:
            return
        data = dlg.values()
        with connect() as con:
            con.execute(
                "INSERT INTO besuche(kunde_id, besuchsdatum, bemerkungen, angelegt_am) VALUES (?,?,?,?)",
                (kid, data["besuchsdatum"], data["bemerkungen"], now_iso()),
            )
        self.current_id = kid
        self.on_kunde_selected()

    def edit_besuch(self):
        row = self.besuche.currentRow()
        if row < 0 or not getattr(self, "_visit_ids", None):
            return
        vid = self._visit_ids[row]
        with connect() as con:
            visit = con.execute("SELECT * FROM besuche WHERE id=?", (vid,)).fetchone()
        dlg = BesuchDialog(self, dict(visit))
        if dlg.exec() != QDialog.Accepted:
            return
        data = dlg.values()
        with connect() as con:
            con.execute(
                "UPDATE besuche SET besuchsdatum=?, bemerkungen=? WHERE id=?",
                (data["besuchsdatum"], data["bemerkungen"], vid),
            )
        self.on_kunde_selected()

    def delete_besuch(self):
        row = self.besuche.currentRow()
        if row < 0 or not getattr(self, "_visit_ids", None):
            return
        if QMessageBox.question(self, "Besuch löschen", "Besuch wirklich löschen?") != QMessageBox.Yes:
            return
        with connect() as con:
            con.execute("DELETE FROM besuche WHERE id=?", (self._visit_ids[row],))
        self.on_kunde_selected()

    def backup(self):
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        target, _ = QFileDialog.getSaveFileName(
            self, "Datenbank sichern", str(Path.home() / f"kleiderkammer_{stamp}.db"), "SQLite (*.db)"
        )
        if not target:
            return
        shutil.copy2(DB_PATH, target)
        self.statusBar().showMessage(f"Sicherung gespeichert: {target}", 8000)
        QMessageBox.information(self, "Sicherung", f"Kopie gespeichert:\n{target}")

    def export_kunden(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Kunden exportieren", str(Path.home() / "kunden.csv"), "CSV (*.csv)"
        )
        if not path:
            return
        with connect() as con:
            rows = con.execute("SELECT * FROM kunden ORDER BY name, vorname").fetchall()
        self._write_csv(path, rows, [
            "kundennummer", "name", "vorname", "telefonnummer", "anzahl_erwachsene",
            "anzahl_kinder", "beduerftig_bis", "bemerkungen",
        ])

    def export_besuche(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Besuche exportieren", str(Path.home() / "besuche.csv"), "CSV (*.csv)"
        )
        if not path:
            return
        with connect() as con:
            rows = con.execute(
                """
                SELECT k.kundennummer, k.name, k.vorname, b.besuchsdatum, b.bemerkungen
                FROM besuche b JOIN kunden k ON k.id = b.kunde_id
                ORDER BY b.besuchsdatum DESC
                """
            ).fetchall()
        self._write_csv(path, rows, ["kundennummer", "name", "vorname", "besuchsdatum", "bemerkungen"])

    def export_jahresauswertung(self):
        with connect() as con:
            jahre = auswertung.jahre_mit_besuchen(con)
        if not jahre:
            QMessageBox.information(self, "Jahresauswertung", "Es sind noch keine Besuche erfasst.")
            return
        auswahl, ok = QInputDialog.getItem(
            self, "Jahresauswertung", "Für welches Jahr?", [str(j) for j in jahre], 0, False
        )
        if not ok:
            return
        jahr = int(auswahl)
        path, _ = QFileDialog.getSaveFileName(
            self, "Jahresauswertung speichern",
            str(Path.home() / f"besuche_{jahr}.xlsx"), "Excel (*.xlsx)",
        )
        if not path:
            return
        try:
            with connect() as con:
                anzahl = auswertung.schreibe_jahresauswertung(con, jahr, path)
        except OSError as exc:
            QMessageBox.warning(
                self, "Jahresauswertung",
                f"Die Datei konnte nicht geschrieben werden (ist sie in Excel geöffnet?):\n{exc}",
            )
            return
        self.statusBar().showMessage(f"Jahresauswertung gespeichert: {path}", 8000)
        QMessageBox.information(
            self, "Jahresauswertung", f"Auswertung {jahr} mit {anzahl} Besuchen gespeichert:\n{path}"
        )

    def _write_csv(self, path: str, rows, fields: list[str]):
        with open(path, "w", newline="", encoding="utf-8-sig") as fh:
            writer = csv.writer(fh, delimiter=";")
            writer.writerow(fields)
            for row in rows:
                writer.writerow([row[f] if row[f] is not None else "" for f in fields])
        QMessageBox.information(self, "Export", f"{len(rows)} Zeilen exportiert:\n{path}")

    def migrate(self):
        ordner = QFileDialog.getExistingDirectory(
            self, "Ordner des alten Programms wählen (mdap.sqlite / Sicherungen *.zip)", str(Path.home())
        )
        if not ordner:
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            ergebnis = migration.baue_import(Path(ordner))
        except Exception as exc:
            QMessageBox.warning(self, "Datenübernahme", f"Die Altdaten konnten nicht gelesen werden:\n{exc}")
            return
        finally:
            QApplication.restoreOverrideCursor()
        with connect() as con:
            vorhanden = con.execute("SELECT COUNT(*) FROM kunden").fetchone()[0]
        frage = (
            f"Gefunden: {len(ergebnis.quellen)} Datei(en), Stammdaten aus „{ergebnis.quellen[-1].name}“ "
            f"(Stand {iso_to_de(ergebnis.quellen[-1].stand)}).\n\n"
            f"Übernommen werden {len(ergebnis.kunden)} Kunden und {ergebnis.anzahl_besuche} Besuche.\n"
            f"Hinweise zu Altdaten: {len(ergebnis.hinweise)} (werden im Protokoll gespeichert).\n\n"
        )
        if vorhanden:
            frage += (
                f"ACHTUNG: Die {vorhanden} vorhandenen Kunden und alle Besuche werden ERSETZT. "
                "Vorher wird automatisch eine Sicherung angelegt.\n\n"
            )
        frage += "Jetzt übernehmen?"
        if QMessageBox.question(self, "Datenübernahme", frage) != QMessageBox.Yes:
            return
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        if vorhanden:
            shutil.copy2(DB_PATH, APP_DIR / f"kleiderkammer_vor_uebernahme_{stamp}.db")
        try:
            with connect() as con:
                migration.schreibe_import(con, ergebnis, now_iso())
        except sqlite3.Error as exc:
            QMessageBox.critical(self, "Datenübernahme", f"Übernahme abgebrochen, nichts geändert:\n{exc}")
            return
        log = APP_DIR / f"uebernahme_{stamp}.txt"
        log.write_text(migration.protokoll(ergebnis), encoding="utf-8-sig")
        self.current_id = None
        self.reload_kunden()
        QMessageBox.information(
            self,
            "Datenübernahme",
            f"{len(ergebnis.kunden)} Kunden und {ergebnis.anzahl_besuche} Besuche übernommen.\n\n"
            "Nicht eindeutig erkannte Angaben stehen in den Bemerkungen des jeweiligen Kunden.\n"
            f"Protokoll:\n{log}",
        )

    def show_license(self):
        datei = resource_path("LICENSE")
        try:
            text = datei.read_text(encoding="utf-8")
        except OSError:
            QMessageBox.warning(self, "Lizenz", "Die Lizenzdatei wurde nicht gefunden.")
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("Lizenz (MIT)")
        dlg.resize(640, 480)
        anzeige = QTextEdit()
        anzeige.setReadOnly(True)
        anzeige.setPlainText(text)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.button(QDialogButtonBox.Close).setText("Schließen")
        buttons.rejected.connect(dlg.reject)
        layout = QVBoxLayout(dlg)
        layout.addWidget(anzeige)
        layout.addWidget(buttons)
        dlg.exec()

    def show_version(self):
        QMessageBox.information(self, "Version", f"Kleiderkammer\nVersion {VERSION}")

    def about(self):
        QMessageBox.information(
            self,
            "Kleiderkammer",
            f"Version {VERSION}\n\n"
            "Lokale Verwaltung von Kunden und Besuchen.\n\n"
            "Berechtigt bis: leer lassen, wenn kein Ablauf hinterlegt ist. "
            "Abgelaufene Daten werden rot markiert.\n"
            "Sicherung über Datei → Datenbank sichern.\n\n"
            f"Datenbank:\n{DB_PATH}",
        )


STYLESHEET = """
QWidget {
    font-size: 16px;
    color: #000000;
}
QMainWindow, QDialog {
    background: #f4f1ea;
}
QLineEdit, QComboBox, QSpinBox, QDateEdit {
    font-size: 16px;
    min-height: 36px;
    padding: 4px 8px;
    background: #ffffff;
    border: 2px solid #000000;
}
/* QTextEdit ohne min-height: sonst überschreibt das Stylesheet setMinimumHeight() */
QTextEdit {
    font-size: 16px;
    padding: 4px 8px;
    background: #ffffff;
    border: 2px solid #000000;
}
QLineEdit:focus, QTextEdit:focus, QComboBox:focus, QSpinBox:focus, QDateEdit:focus {
    border: 3px solid #0b3d91;
    background: #fffbe0;
}
QPushButton {
    font-size: 16px;
    font-weight: 600;
    min-height: 42px;
    padding: 6px 14px;
    background: #1f4a3e;
    color: #ffffff;
    border: 2px solid #0f2b24;
    border-radius: 4px;
}
QPushButton:hover {
    background: #2f5d50;
}
QPushButton:pressed {
    background: #0f2b24;
}
QPushButton:focus {
    border: 3px solid #000000;
}
QPushButton:disabled {
    background: #cfc9bc;
    color: #3a3a3a;
    border: 2px solid #6b6458;
}
QTableWidget {
    font-size: 16px;
    background: #ffffff;
    border: 2px solid #000000;
    gridline-color: #6b6458;
    selection-background-color: #0b3d91;
    selection-color: #ffffff;
}
QTableWidget::item {
    padding: 4px;
}
QTableWidget::item:selected, QTableWidget::item:selected:!active {
    background: #0b3d91;
    color: #ffffff;
}
QHeaderView::section {
    font-size: 16px;
    font-weight: 700;
    padding: 8px;
    background: #d6cfbf;
    color: #000000;
    border: 1px solid #6b6458;
}
QLabel {
    font-size: 16px;
}
QMenuBar {
    background: #e4ddcd;
}
QMenuBar::item {
    padding: 6px 12px;
    background: transparent;
}
QMenuBar::item:selected {
    background: #0b3d91;
    color: #ffffff;
}
QMenu {
    background: #ffffff;
    border: 2px solid #000000;
}
QMenu::item {
    padding: 8px 32px 8px 16px;
}
QMenu::item:selected {
    background: #0b3d91;
    color: #ffffff;
}
QMenu::separator {
    height: 2px;
    background: #6b6458;
    margin: 4px 8px;
}
QStatusBar {
    font-size: 16px;
}
"""


def main():
    init_db()
    app = QApplication(sys.argv)
    icon_file = resource_path("icon.ico")
    if icon_file.exists():
        app.setWindowIcon(QIcon(str(icon_file)))
    app.setStyleSheet(STYLESHEET)
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()