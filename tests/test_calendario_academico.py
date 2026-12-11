import os
import sqlite3
from pathlib import Path
from uuid import uuid4

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QDate, QSettings
from PySide6.QtSql import QSqlDatabase, QSqlQuery
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QMessageBox,
    QStyleOptionViewItem,
)

from interfaz.pyside6 import calendario_academico
from interfaz.pyside6.calendario_academico import (
    CalendarioAcademico,
    DialogoCalendarioAcademico,
)


@pytest.fixture
def aplicacion():
    return QApplication.instance() or QApplication([])


def test_crud_calendario_academico(tmp_path, monkeypatch, aplicacion):
    schema_path = (
        Path(__file__).resolve().parents[1]
        / "scripts"
        / "estructura_db_singleton_estudiante.sql"
    )
    database_path = tmp_path / "calendario_academico.db"
    with sqlite3.connect(database_path) as connection:
        connection.executescript(schema_path.read_text(encoding="utf-8"))
        connection.execute(
            "INSERT INTO Facultad (nombre, siglas) VALUES (?, ?)",
            ("Facultad de Ciencias", "FC"),
        )

    connection_name = f"calendario-academico-test-{uuid4()}"
    database = QSqlDatabase.addDatabase("QSQLITE", connection_name)
    database.setDatabaseName(str(database_path))
    assert database.open(), database.lastError().text()
    monkeypatch.setattr(calendario_academico, "obtener_conexion", lambda: database)
    ruta_configuracion = tmp_path / "crono.ini"
    monkeypatch.setattr(calendario_academico, "CONFIG_CRONO", ruta_configuracion)

    page = CalendarioAcademico()
    assert page.modelo is not None
    dialogo_agregar = DialogoCalendarioAcademico(page.modelo, page.tabla)
    dialogo_agregar.line_periodo.setText("2026-1")
    dialogo_agregar.line_actividad.setText("Inicio de clases")
    dialogo_agregar.date_inicio.setDate(QDate(2026, 3, 2))
    dialogo_agregar.check_fecha_fin.setChecked(True)
    dialogo_agregar.date_fin.setDate(QDate(2026, 3, 6))
    dialogo_agregar.line_hora.setText("09:00")
    dialogo_agregar.text_detalle.setPlainText("Comienzo del período")
    dialogo_agregar.text_original.setPlainText("Fuente institucional")
    dialogo_agregar.on_aplicar()

    assert page.modelo.select()
    assert page.modelo.rowCount() == 1
    registro = page.modelo.record(0)
    assert registro.value("periodo_academico") == "2026-1"
    assert registro.value("actividad") == "Inicio de clases"
    assert registro.value("fecha_inicio") == "2026-03-02"
    assert registro.value("fecha_fin") == "2026-03-06"
    assert registro.value("hora") == "09:00"

    dialogo_editar = DialogoCalendarioAcademico(page.modelo, page.tabla, fila=0)
    assert dialogo_editar.combo_facultad.currentData() == 1
    dialogo_editar.line_actividad.setText("Inicio del período")
    dialogo_editar.on_aplicar()
    assert page.modelo.record(0).value("actividad") == "Inicio del período"

    page.on_buscar("institucional")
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

    archivo_csv = tmp_path / "calendario.csv"
    archivo_csv.write_text(
        "facultad,periodo_academico,actividad,fecha_inicio,fecha_fin,hora,detalle,texto_original\n"
        "FC,2026-1,Inicio de clases,2026-03-02,,09:00,Comienzo del período,Fuente 2026\n"
        "Facultad de Ciencias,2027-1,Exámenes,2027-06-22,2027-06-26,,Evaluaciones,Fuente 2027\n",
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
    assert configuracion.value(calendario_academico.CLAVE_UBICACION_IMPORTACION) == str(
        tmp_path
    )
    assert page.modelo.rowCount() == 2
    assert {
        str(page.modelo.record(fila).value("actividad"))
        for fila in range(page.modelo.rowCount())
    } == {"Inicio de clases", "Exámenes"}
    assert page.combo_periodo.findData("2026-1") >= 0
    assert page.combo_periodo.findData("2027-1") >= 0

    page.combo_periodo.setCurrentIndex(page.combo_periodo.findData("2027-1"))
    assert page.modelo.rowCount() == 1
    assert page.tabla.model().rowCount() == 1
    page.combo_periodo.setCurrentIndex(page.combo_periodo.findData("*"))

    delegado_facultad = page.tabla.itemDelegateForColumn(
        calendario_academico.INDICES_COLUMNAS["id_facultad"]
    )
    opcion_facultad = QStyleOptionViewItem()
    delegado_facultad.initStyleOption(
        opcion_facultad,
        page.tabla.model().index(0, calendario_academico.INDICES_COLUMNAS["id_facultad"]),
    )
    assert opcion_facultad.text == "FC"

    insertar_evento = QSqlQuery(database)
    assert insertar_evento.prepare(
        "INSERT INTO Calendario_Academico "
        "(id_facultad, periodo_academico, actividad, fecha_inicio) "
        "VALUES (1, '2026-1', ?, '2026-01-01')"
    )
    for numero in range(49):
        insertar_evento.addBindValue(f"Evento adicional {numero}")
        assert insertar_evento.exec(), insertar_evento.lastError().text()
    assert page.modelo.select()
    assert page.tabla.model().rowCount() == 50
    assert page.button_pagina_siguiente.isEnabled()
    page._cambiar_pagina(1)
    assert page.tabla.model().rowCount() == 1
    assert page.label_pagina.text().startswith("Página 2 de 2")
    page.combo_periodo.setCurrentIndex(page.combo_periodo.findData("2027-1"))
    assert page.modelo.rowCount() == 1
    assert page.tabla.model().rowCount() == 1

    actualizar_siglas = QSqlQuery(database)
    assert actualizar_siglas.exec("UPDATE Facultad SET siglas = '' WHERE id_facultad = 1")
    page.combo_periodo.setCurrentIndex(page.combo_periodo.findData("*"))
    assert page.modelo.select()
    opcion_facultad = QStyleOptionViewItem()
    delegado_facultad.initStyleOption(
        opcion_facultad,
        page.tabla.model().index(0, calendario_academico.INDICES_COLUMNAS["id_facultad"]),
    )
    assert opcion_facultad.text == "Facultad de Ciencias"

    id_evento_editar = int(page.modelo.record(0).value("id_calendario"))
    dialogo_desde_calendario = page.editar_por_id(id_evento_editar)
    assert dialogo_desde_calendario is not None
    assert dialogo_desde_calendario.line_actividad.text() == "Inicio de clases"
    dialogo_desde_calendario.line_actividad.setText("Inicio editado desde calendario")
    dialogo_desde_calendario.on_aplicar()
    aplicacion.processEvents()
    assert page.modelo.filter() == ""
    assert page.modelo.rowCount() == 51
    assert any(
        page.modelo.record(fila).value("actividad")
        == "Inicio editado desde calendario"
        for fila in range(page.modelo.rowCount())
    )

    del dialogo_agregar, dialogo_editar
    page.modelo = None
    page.deleteLater()
    aplicacion.processEvents()
    database.close()
    del database
    QSqlDatabase.removeDatabase(connection_name)


def test_leer_calendario_academico_csv_valida_fechas_y_campos_opcionales(
    tmp_path,
):
    archivo_csv = tmp_path / "calendario.csv"
    archivo_csv.write_text(
        "FACULTAD;PERIODO_ACADEMICO;ACTIVIDAD;FECHA_INICIO;FECHA_FIN;HORA;DETALLE\n"
        "FC;2026-1;Inicio de clases;2026-03-02;;09:00;Inicio del período\n",
        encoding="utf-8",
    )

    actividades = calendario_academico._leer_calendario_academico_csv(
        str(archivo_csv)
    )

    assert actividades == [
        {
            "numero_fila": 2,
            "facultad": "FC",
            "periodo_academico": "2026-1",
            "actividad": "Inicio de clases",
            "fecha_inicio": "2026-03-02",
            "fecha_fin": None,
            "hora": "09:00",
            "detalle": "Inicio del período",
            "texto_original": None,
        }
    ]


def test_leer_calendario_academico_csv_rechaza_fecha_fin_anterior(
    tmp_path,
):
    archivo_csv = tmp_path / "calendario-invalido.csv"
    archivo_csv.write_text(
        "facultad,periodo_academico,actividad,fecha_inicio,fecha_fin\n"
        "FC,2026-1,Inicio de clases,2026-03-02,2026-03-01\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="anterior"):
        calendario_academico._leer_calendario_academico_csv(str(archivo_csv))
