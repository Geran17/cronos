import os
import sqlite3
from pathlib import Path
from uuid import uuid4

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings
from PySide6.QtSql import QSqlDatabase
from PySide6.QtWidgets import QApplication

from interfaz.pyside6 import mainWindow
from interfaz.pyside6.mainWindow import (
    DialogoDuracionExtendida,
    DockMenu,
    TabPrincipal,
)
from utilidades.configuraciones import clave_duracion_extendida


def test_dialogo_guarda_duracion_extendida(tmp_path, monkeypatch):
    aplicacion = QApplication.instance() or QApplication([])
    schema_path = (
        Path(__file__).resolve().parents[1]
        / "scripts"
        / "estructura_db_singleton_estudiante.sql"
    )
    database_path = tmp_path / "duracion_extendida.db"
    with sqlite3.connect(database_path) as connection:
        connection.executescript(schema_path.read_text(encoding="utf-8"))
        connection.executemany(
            "INSERT INTO Carrera (codigo, nombre, duracion, titulacion) "
            "VALUES (?, ?, ?, ?)",
            [
                ("INF-2025", "Ingeniería Informática", 4, "Licenciatura"),
                ("MAT-2025", "Matemática", 5, "Licenciatura"),
            ],
        )
    connection_name = f"duracion-extendida-test-{uuid4()}"
    database = QSqlDatabase.addDatabase("QSQLITE", connection_name)
    database.setDatabaseName(str(database_path))
    assert database.open(), database.lastError().text()
    monkeypatch.setattr(mainWindow, "obtener_conexion", lambda: database)

    config_path = tmp_path / "crono.ini"
    monkeypatch.setattr(mainWindow, "CONFIG_CRONO", config_path)

    menu = DockMenu(TabPrincipal())
    assert menu.item_duracion_extendida.parent() is menu.item_configuraciones
    assert menu.item_duracion_extendida.text(0) == "Duración extendida"
    assert not menu.item_duracion_extendida.icon(0).isNull()
    monkeypatch.setattr(DialogoDuracionExtendida, "exec", lambda _self: 0)
    menu.on_item_clicked(menu.item_duracion_extendida, 0)
    assert isinstance(menu.dialogo_duracion_extendida, DialogoDuracionExtendida)

    dialogo = DialogoDuracionExtendida()
    assert dialogo.spin_duracion.value() == 0
    assert dialogo.combo_carrera.count() == 2
    id_primera_carrera = dialogo.combo_carrera.itemData(0)
    id_segunda_carrera = dialogo.combo_carrera.itemData(1)
    assert id_primera_carrera != id_segunda_carrera
    dialogo.combo_carrera.setCurrentIndex(1)
    assert dialogo.spin_duracion.value() == 0

    dialogo.spin_duracion.setValue(6)
    dialogo._guardar()

    settings = QSettings(str(config_path), QSettings.Format.IniFormat)
    assert settings.value(clave_duracion_extendida(id_segunda_carrera), type=int) == 6
    assert settings.value(clave_duracion_extendida(id_primera_carrera), 0, type=int) == 0

    dialogo_reabierto = DialogoDuracionExtendida()
    dialogo_reabierto.combo_carrera.setCurrentIndex(1)
    assert dialogo_reabierto.spin_duracion.value() == 6

    database.close()
    QSqlDatabase.removeDatabase(connection_name)
    del dialogo, dialogo_reabierto, menu, database, aplicacion
