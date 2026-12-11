import os
import sqlite3
from pathlib import Path
from uuid import uuid4

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QDate, QSettings
from PySide6.QtSql import QSqlDatabase
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QMessageBox,
    QStyleOptionViewItem,
)

from interfaz.pyside6 import calendario_institucional
from interfaz.pyside6.calendario_institucional import (
    CalendarioInstitucional,
    DialogoCalendarioInstitucional,
)


@pytest.fixture
def aplicacion():
    return QApplication.instance() or QApplication([])


def test_crud_calendario_institucional(tmp_path, monkeypatch, aplicacion):
    schema_path = (
        Path(__file__).resolve().parents[1]
        / "scripts"
        / "estructura_db_singleton_estudiante.sql"
    )
    database_path = tmp_path / "calendario_institucional.db"
    with sqlite3.connect(database_path) as connection:
        connection.executescript(schema_path.read_text(encoding="utf-8"))
        connection.execute(
            "INSERT INTO Facultad (nombre, siglas) VALUES (?, ?)",
            ("Facultad de Ciencias", "FC"),
        )

    connection_name = f"calendario-institucional-test-{uuid4()}"
    database = QSqlDatabase.addDatabase("QSQLITE", connection_name)
    database.setDatabaseName(str(database_path))
    assert database.open(), database.lastError().text()
    monkeypatch.setattr(calendario_institucional, "obtener_conexion", lambda: database)
    ruta_configuracion = tmp_path / "crono.ini"
    monkeypatch.setattr(calendario_institucional, "CONFIG_CRONO", ruta_configuracion)

    page = CalendarioInstitucional()
    assert page.modelo is not None
    dialogo_agregar = DialogoCalendarioInstitucional(page.modelo, page.tabla)
    dialogo_agregar.text_descripcion.setPlainText("Aniversario de la institución")
    dialogo_agregar.line_tipo_evento.setText("Aniversario")
    dialogo_agregar.date_inicio.setDate(QDate(2026, 8, 15))
    dialogo_agregar.check_fecha_fin.setChecked(True)
    dialogo_agregar.date_fin.setDate(QDate(2026, 8, 15))
    dialogo_agregar.check_es_fijo.setChecked(True)
    dialogo_agregar.line_estado.setText("Activo")
    dialogo_agregar.check_fecha_registro.setChecked(True)
    dialogo_agregar.date_registro.setDate(QDate(2026, 1, 10))
    dialogo_agregar.text_observaciones.setPlainText("Se repite cada año")
    dialogo_agregar.on_aplicar()

    assert page.modelo.select()
    assert page.modelo.rowCount() == 1
    registro = page.modelo.record(0)
    assert registro.value("fecha_inicio") == "2026-08-15"
    assert registro.value("fecha_fin") == "2026-08-15"
    assert registro.value("descripcion") == "Aniversario de la institución"
    assert registro.value("tipo_evento") == "Aniversario"
    assert registro.value("es_fijo") == 1
    assert registro.value("estado") == "Activo"
    assert registro.value("fecha_registro") == "2026-01-10"

    dialogo_editar = DialogoCalendarioInstitucional(page.modelo, page.tabla, fila=0)
    assert dialogo_editar.combo_facultad.currentData() == 1
    assert dialogo_editar.check_es_fijo.isChecked()
    dialogo_editar.line_estado.setText("Suspendido")
    dialogo_editar.on_aplicar()
    assert page.modelo.record(0).value("estado") == "Suspendido"

    page.on_buscar("Facultad de Ciencias")
    assert page.modelo.rowCount() == 1
    page.on_buscar("sin coincidencias")
    assert page.modelo.rowCount() == 0
    page.on_buscar("")
    page.tabla.selectRow(0)
    monkeypatch.setattr(
        QMessageBox,
        "question",
        lambda *args, **kwargs: QMessageBox.StandardButton.Yes,
    )
    page.on_dialogo_eliminar()
    assert page.modelo.rowCount() == 0

    archivo_csv = tmp_path / "calendario-institucional.csv"
    archivo_csv.write_text(
        "facultad,fecha_inicio,fecha_fin,descripcion,tipo_evento,"
        "es_fijo,estado,observaciones,fecha_registro\n"
        "FC,2026-08-15,2026-08-15,Aniversario,Feriado,sí,Activo,"
        "Se repite cada año,2026-01-10\n"
        "Facultad de Ciencias,2027-12-24,,Víspera,Institucional,no,,,\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(
        QFileDialog,
        "getOpenFileName",
        lambda *_args, **_kwargs: (str(archivo_csv), ""),
    )
    monkeypatch.setattr(QMessageBox, "information", lambda *_args: None)
    assert page.push_importar.text() == "Importar CSV"
    page.on_importar_csv()

    configuracion = QSettings(
        str(ruta_configuracion),
        QSettings.Format.IniFormat,
    )
    assert configuracion.value(
        calendario_institucional.CLAVE_UBICACION_IMPORTACION
    ) == str(tmp_path)
    assert page.modelo.rowCount() == 2
    eventos_por_descripcion = {
        str(page.modelo.record(fila).value("descripcion")): page.modelo.record(fila)
        for fila in range(page.modelo.rowCount())
    }
    assert eventos_por_descripcion["Aniversario"].value("es_fijo") == 1
    assert eventos_por_descripcion["Aniversario"].value("fecha_registro") == "2026-01-10"
    assert eventos_por_descripcion["Víspera"].value("es_fijo") == 0
    assert eventos_por_descripcion["Víspera"].value("estado") == "Activo"
    assert page.combo_filtro_anio.findData("2026") >= 0
    assert page.combo_filtro_anio.findData("2027") >= 0

    page.combo_filtro_anio.setCurrentIndex(page.combo_filtro_anio.findData("2027"))
    assert page.modelo.rowCount() == 1
    assert page.tabla.model().rowCount() == 1
    delegado_facultad = page.tabla.itemDelegateForColumn(
        calendario_institucional.INDICES_COLUMNAS["id_facultad"]
    )
    opcion_facultad = QStyleOptionViewItem()
    delegado_facultad.initStyleOption(
        opcion_facultad,
        page.tabla.model().index(
            0,
            calendario_institucional.INDICES_COLUMNAS["id_facultad"],
        ),
    )
    assert opcion_facultad.text == "FC"

    page.combo_filtro_anio.setCurrentIndex(
        page.combo_filtro_anio.findData("*")
    )
    id_evento_editar = int(page.modelo.record(0).value("id_evento"))
    dialogo_desde_calendario = page.editar_por_id(id_evento_editar)
    assert dialogo_desde_calendario is not None
    assert (
        dialogo_desde_calendario.text_descripcion.toPlainText()
        == "Aniversario"
    )
    dialogo_desde_calendario.line_estado.setText("Actualizado desde calendario")
    dialogo_desde_calendario.on_aplicar()
    aplicacion.processEvents()
    assert page.modelo.filter() == ""
    assert page.modelo.rowCount() == 2
    assert any(
        page.modelo.record(fila).value("estado")
        == "Actualizado desde calendario"
        for fila in range(page.modelo.rowCount())
    )

    del dialogo_agregar, dialogo_editar
    page.modelo = None
    page.deleteLater()
    aplicacion.processEvents()
    database.close()
    del database
    QSqlDatabase.removeDatabase(connection_name)


def test_leer_calendario_institucional_csv_valida_booleano_y_fecha(
    tmp_path,
):
    archivo_csv = tmp_path / "calendario.csv"
    archivo_csv.write_text(
        "facultad;fecha_inicio;fecha_fin;descripcion;tipo_evento;es_fijo\n"
        "FC;2026-08-15;;Aniversario;Feriado;Sí\n",
        encoding="utf-8",
    )

    eventos = calendario_institucional._leer_calendario_institucional_csv(
        str(archivo_csv)
    )

    assert eventos[0]["es_fijo"] == 1
    assert eventos[0]["fecha_fin"] is None
    assert eventos[0]["estado"] == "Activo"


def test_leer_calendario_institucional_csv_rechaza_booleano_invalido(
    tmp_path,
):
    archivo_csv = tmp_path / "calendario-invalido.csv"
    archivo_csv.write_text(
        "facultad,fecha_inicio,descripcion,tipo_evento,es_fijo\n"
        "FC,2026-08-15,Aniversario,Feriado,anual\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="es_fijo"):
        calendario_institucional._leer_calendario_institucional_csv(
            str(archivo_csv)
        )
