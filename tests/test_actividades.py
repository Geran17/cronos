import os
import sqlite3
from pathlib import Path
from uuid import uuid4

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QDate, QItemSelectionModel, QSettings, Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtSql import QSqlDatabase, QSqlQuery
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QDialog,
    QFileDialog,
    QHeaderView,
    QMessageBox,
    QStyleOptionViewItem,
)

from interfaz.pyside6 import actividades
from interfaz.pyside6.actividades import (
    INDICES_COLUMNAS,
    Actividades,
    DelegadoColorActividad,
    DialogoActividad,
    DialogoSeleccionInscripcion,
)
from interfaz.pyside6.tipos_actividades import CLAVE_COLORES


@pytest.fixture
def aplicacion():
    return QApplication.instance() or QApplication([])


def test_crud_actividad(tmp_path, monkeypatch, aplicacion):
    schema_path = (
        Path(__file__).resolve().parents[1]
        / "scripts"
        / "estructura_db_singleton_estudiante.sql"
    )
    database_path = tmp_path / "actividades.db"
    with sqlite3.connect(database_path) as connection:
        connection.executescript(schema_path.read_text(encoding="utf-8"))
        connection.execute(
            "INSERT INTO Asignatura (codigo, nombre, credito) VALUES (?, ?, ?)",
            ("MAT101", "Matemática", 4),
        )
        connection.execute(
            "INSERT INTO Asignatura (codigo, nombre, credito) VALUES (?, ?, ?)",
            ("QUI101", "Química", 4),
        )
        connection.execute(
            "INSERT INTO Inscripcion "
            "(id_asignatura, fecha_inscripcion, semestre, periodo, seccion, estado) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (1, "2025-03-01", "1er Semestre", "1er Periodo", "Seccion B", "Aprobado"),
        )
        connection.execute(
            "INSERT INTO Inscripcion "
            "(id_asignatura, fecha_inscripcion, semestre, periodo, seccion, estado) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (1, "2026-03-01", "2do Semestre", "2do. Periodo", "Seccion C", "Cursando"),
        )
        connection.execute(
            "INSERT INTO TipoActividad (nombre, siglas, prioridad) "
            "VALUES (?, ?, ?)",
            ("Examen", "EX", "alta"),
        )
        connection.execute(
            "INSERT INTO TipoActividad (nombre, siglas, prioridad) "
            "VALUES (?, ?, ?)",
            ("Tarea", "TA", "media"),
        )

    connection_name = f"actividades-test-{uuid4()}"
    database = QSqlDatabase.addDatabase("QSQLITE", connection_name)
    database.setDatabaseName(str(database_path))
    assert database.open(), database.lastError().text()
    monkeypatch.setattr(actividades, "obtener_conexion", lambda: database)
    config_path = tmp_path / "crono.ini"
    monkeypatch.setattr(actividades, "CONFIG_CRONO", config_path)
    settings = QSettings(str(config_path), QSettings.Format.IniFormat)
    settings.setValue(f"{CLAVE_COLORES}/1", "#336699")
    settings.sync()

    page = Actividades()
    assert page.modelo is not None

    add_dialog = DialogoActividad(page.modelo, page.tabla)
    assert add_dialog.line_inscripcion.isReadOnly()
    picker = DialogoSeleccionInscripcion(page.modelo.database())
    assert picker.carga_valida
    assert picker.tabla_inscripciones.rowCount() == 2
    assert picker.combo_anio.count() == 3
    assert picker.combo_periodo.count() == 3
    assert picker.combo_estado.count() == 3

    def seleccionar_inscripcion(dialogo):
        dialogo.tabla_inscripciones.sortItems(
            1,
            Qt.SortOrder.AscendingOrder,
        )
        fila_2025 = next(
            fila
            for fila in range(dialogo.tabla_inscripciones.rowCount())
            if dialogo.tabla_inscripciones.item(fila, 1).text() == "2025"
        )
        fila_2026 = next(
            fila
            for fila in range(dialogo.tabla_inscripciones.rowCount())
            if dialogo.tabla_inscripciones.item(fila, 1).text() == "2026"
        )
        dialogo.combo_estado.setCurrentIndex(
            dialogo.combo_estado.findData("Cursando")
        )
        assert dialogo.tabla_inscripciones.isRowHidden(fila_2025)
        assert not dialogo.tabla_inscripciones.isRowHidden(fila_2026)
        dialogo.combo_estado.setCurrentIndex(
            dialogo.combo_estado.findData("Aprobado")
        )
        dialogo.combo_periodo.setCurrentIndex(
            dialogo.combo_periodo.findData("1er Periodo")
        )
        assert not dialogo.tabla_inscripciones.isRowHidden(fila_2025)
        assert dialogo.tabla_inscripciones.isRowHidden(fila_2026)
        dialogo.combo_anio.setCurrentIndex(dialogo.combo_anio.findData("2025"))
        assert not dialogo.tabla_inscripciones.isRowHidden(fila_2025)
        assert dialogo.tabla_inscripciones.isRowHidden(fila_2026)
        dialogo.tabla_inscripciones.selectRow(fila_2025)
        dialogo._aceptar()
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(DialogoSeleccionInscripcion, "exec", seleccionar_inscripcion)
    add_dialog.on_seleccionar_inscripcion()
    assert add_dialog.inscripcion_id == 1
    assert add_dialog.line_inscripcion.text() == (
        "MAT101 - Matemática - Año 2025 - 1er Periodo - Seccion B - Aprobado"
    )
    assert "1er Semestre" not in add_dialog.line_inscripcion.text()
    add_dialog.line_titulo.setText("Examen parcial")
    add_dialog.check_inicio.setChecked(True)
    add_dialog.date_inicio.setDate(QDate(2025, 4, 1))
    add_dialog.check_limite.setChecked(True)
    add_dialog.date_limite.setDate(QDate(2025, 4, 8))
    assert add_dialog.line_dias.text() == "7"
    add_dialog.line_puntaje.setText("20")
    add_dialog.combo_estado.setCurrentIndex(
        add_dialog.combo_estado.findText("Pendiente")
    )
    add_dialog.on_aplicar()

    assert page.modelo.select()
    assert page.modelo.rowCount() == 1
    assert str(page.modelo.record(0).value("titulo")) == "Examen parcial"
    assert page.modelo.record(0).value("dias_desarrollo") == 7
    assert page.tabla.horizontalHeader().sectionResizeMode(3) == (
        QHeaderView.ResizeMode.ResizeToContents
    )
    delegado_numerico = page.tabla.itemDelegateForColumn(
        INDICES_COLUMNAS["dias_desarrollo"]
    )
    opcion_numerica = QStyleOptionViewItem()
    delegado_numerico.initStyleOption(
        opcion_numerica,
        page.modelo.index(0, INDICES_COLUMNAS["dias_desarrollo"]),
    )
    assert opcion_numerica.displayAlignment & Qt.AlignmentFlag.AlignRight
    delegado = page.tabla.itemDelegateForColumn(
        INDICES_COLUMNAS["id_tipoactividad"]
    )
    assert isinstance(delegado, DelegadoColorActividad)
    opcion = QStyleOptionViewItem()
    delegado.initStyleOption(
        opcion,
        page.modelo.index(0, INDICES_COLUMNAS["id_tipoactividad"]),
    )
    assert opcion.backgroundBrush.style() == Qt.BrushStyle.NoBrush
    assert opcion.palette.color(QPalette.ColorRole.Text) == QColor("#336699")

    second_dialog = DialogoActividad(page.modelo, page.tabla)
    second_dialog.inscripcion_id = 2
    second_dialog.line_inscripcion.setText("MAT101 - Matemática - Año 2026")
    second_dialog.combo_tipo.setCurrentIndex(second_dialog.combo_tipo.findData(2))
    second_dialog.line_titulo.setText("Tarea 2026")
    second_dialog.combo_estado.setCurrentIndex(
        second_dialog.combo_estado.findText("Entregada")
    )
    second_dialog.on_aplicar()
    assert page.modelo.rowCount() == 2

    consulta_adjunto = QSqlQuery(db=page.modelo.database())
    assert consulta_adjunto.exec(
        "INSERT INTO ArchivoAdjunto (ruta_relativa, nombre) "
        "VALUES ('ruta/compartida.pdf', 'compartida.pdf')"
    )
    id_adjunto_compartido = int(consulta_adjunto.lastInsertId())
    assert consulta_adjunto.exec(
        "INSERT INTO ArchivoAdjunto (ruta_relativa, nombre) "
        "VALUES ('ruta/individual.pdf', 'individual.pdf')"
    )
    id_adjunto_individual = int(consulta_adjunto.lastInsertId())
    for id_actividad, id_adjunto in (
        (1, id_adjunto_compartido),
        (2, id_adjunto_compartido),
        (1, id_adjunto_individual),
    ):
        assert consulta_adjunto.prepare(
            "INSERT INTO ActividadAdjunto (id_actividad, id_adjunto) VALUES (?, ?)"
        )
        consulta_adjunto.addBindValue(id_actividad)
        consulta_adjunto.addBindValue(id_adjunto)
        assert consulta_adjunto.exec(), consulta_adjunto.lastError().text()

    page._actualizar_conteos_adjuntos()
    columna_adjuntos = INDICES_COLUMNAS["adjuntos"]
    assert page.modelo.columnCount() == columna_adjuntos + 1
    assert page.modelo_paginado.columnCount() == page.modelo.columnCount()
    assert page.modelo_paginado.headerData(
        columna_adjuntos,
        Qt.Orientation.Horizontal,
    ) == "Adjuntos"
    conteos_por_actividad = {}
    for fila in range(page.modelo_paginado.rowCount()):
        indice = page.modelo_paginado.index(fila, columna_adjuntos)
        indice_origen = page.modelo_paginado.mapToSource(
            page.modelo_paginado.index(fila, 0)
        )
        id_actividad = int(
            page.modelo.record(indice_origen.row()).value("id_actividad")
        )
        conteos_por_actividad[id_actividad] = indice.data()
    assert conteos_por_actividad == {1: 2, 2: 1}

    page.modelo_paginado.sort(columna_adjuntos, Qt.SortOrder.AscendingOrder)
    assert [
        page.modelo_paginado.index(fila, columna_adjuntos).data()
        for fila in range(page.modelo_paginado.rowCount())
    ] == [1, 2]
    page.modelo_paginado.sort(
        INDICES_COLUMNAS["id_actividad"],
        Qt.SortOrder.AscendingOrder,
    )
    assert consulta_adjunto.prepare(
        "DELETE FROM ActividadAdjunto WHERE id_actividad = ? AND id_adjunto = ?"
    )
    consulta_adjunto.addBindValue(1)
    consulta_adjunto.addBindValue(id_adjunto_individual)
    assert consulta_adjunto.exec(), consulta_adjunto.lastError().text()
    page._actualizar_conteos_adjuntos()
    assert page.modelo.record(0).value("cantidad_adjuntos") == 1

    delegado_asignatura = page.tabla.itemDelegateForColumn(
        INDICES_COLUMNAS["id_inscripcion"]
    )
    opcion_asignatura = QStyleOptionViewItem()
    delegado_asignatura.initStyleOption(
        opcion_asignatura,
        page.modelo.index(0, INDICES_COLUMNAS["id_inscripcion"]),
    )
    assert opcion_asignatura.text == "MAT101 - Matemática"

    dialogo_desde_calendario = page.editar_por_id(1)
    assert dialogo_desde_calendario is not None
    assert dialogo_desde_calendario.line_titulo.text() == "Examen parcial"
    dialogo_desde_calendario.line_titulo.setText("Editado desde calendario")
    dialogo_desde_calendario.on_aplicar()
    aplicacion.processEvents()
    assert page.modelo.record(0).value("id_actividad") == 1
    assert page.modelo.rowCount() == 2
    assert page.modelo.record(0).value("titulo") == "Editado desde calendario"

    assert page.tabla.contextMenuPolicy() == Qt.ContextMenuPolicy.CustomContextMenu
    assert page.tabla.selectionMode() == (
        QAbstractItemView.SelectionMode.ExtendedSelection
    )
    page.show()
    aplicacion.processEvents()
    indice_contextual = page.modelo_paginado.index(
        1,
        INDICES_COLUMNAS["titulo"],
    )
    posicion_contextual = page.tabla.visualRect(indice_contextual).center()
    acciones_contextuales = []
    with monkeypatch.context() as contexto:
        contexto.setattr(
            page,
            "on_dialogo_editar",
            lambda: acciones_contextuales.append("editar"),
        )
        contexto.setattr(
            page,
            "on_dialogo_eliminar",
            lambda: acciones_contextuales.append("eliminar"),
        )
        contexto.setattr(
            page,
            "_ejecutar_menu_contextual",
            lambda menu, _: next(
                accion
                for accion in menu.actions()
                if accion.text() == "Editar"
            ).trigger(),
        )
        page._mostrar_menu_contextual(posicion_contextual)
        assert page.tabla.currentIndex().row() == 1
        assert [fila.row() for fila in page.tabla.selectionModel().selectedRows()] == [
            1
        ]
        assert acciones_contextuales == ["editar"]

        seleccion = page.tabla.selectionModel()
        seleccion.select(
            page.modelo_paginado.index(0, 0),
            QItemSelectionModel.SelectionFlag.Select
            | QItemSelectionModel.SelectionFlag.Rows,
        )
        assert {
            fila.row() for fila in seleccion.selectedRows()
        } == {0, 1}

        actividades_adjuntos = []

        class DialogoAdjuntosFalso:
            def __init__(self, conexion, actividades, parent):
                actividades_adjuntos.extend(actividades)

            def exec(self):
                return QDialog.DialogCode.Accepted

        contexto.setattr(
            actividades,
            "DialogoAdjuntos",
            DialogoAdjuntosFalso,
        )
        contexto.setattr(
            page,
            "_ejecutar_menu_contextual",
            lambda menu, _: next(
                accion
                for accion in menu.actions()
                if accion.text() == "Adjuntar archivos"
            ).trigger(),
        )
        page._mostrar_menu_contextual(posicion_contextual)
        assert {actividad["id"] for actividad in actividades_adjuntos} == {1, 2}

        contexto.setattr(
            page,
            "_ejecutar_menu_contextual",
            lambda menu, _: next(
                accion
                for accion in menu.actions()
                if accion.text() == "Eliminar"
            ).trigger(),
        )
        page._mostrar_menu_contextual(posicion_contextual)
        assert acciones_contextuales == ["editar", "eliminar"]

        contexto.setattr(
            page,
            "_ejecutar_menu_contextual",
            lambda menu, _: next(
                accion
                for accion in menu.actions()
                if accion.text() == "Cambiar estado"
            ).menu().actions()[2].trigger(),
        )
        page._mostrar_menu_contextual(posicion_contextual)
        assert {
            page.modelo.record(fila).value("estado")
            for fila in range(page.modelo.rowCount())
        } == {"Calificada"}
        assert not page.tabla.selectionModel().selectedRows()

    restaurar_estados = QSqlQuery(db=page.modelo.database())
    assert restaurar_estados.exec(
        "UPDATE Actividad SET estado = 'Pendiente' "
        "WHERE titulo = 'Editado desde calendario'"
    )
    assert restaurar_estados.exec(
        "UPDATE Actividad SET titulo = 'Examen parcial' "
        "WHERE titulo = 'Editado desde calendario'"
    )
    assert restaurar_estados.exec(
        "UPDATE Actividad SET estado = 'Entregada' "
        "WHERE titulo = 'Tarea 2026'"
    )
    assert page.modelo.select()
    page.close()

    page.combo_filtro_asignatura.setCurrentIndex(
        page.combo_filtro_asignatura.findData(1)
    )
    assert page.modelo.rowCount() == 2
    page.combo_filtro_asignatura.setCurrentIndex(0)

    assert page.tabla.isSortingEnabled()
    page.tabla.sortByColumn(
        INDICES_COLUMNAS["titulo"],
        Qt.SortOrder.AscendingOrder,
    )
    assert page.modelo.record(0).value("titulo") == "Examen parcial"
    page.tabla.sortByColumn(
        INDICES_COLUMNAS["titulo"],
        Qt.SortOrder.DescendingOrder,
    )
    assert page.modelo.record(0).value("titulo") == "Tarea 2026"

    page.combo_filtro_anio.setCurrentIndex(
        page.combo_filtro_anio.findData("2026")
    )
    assert page.modelo.rowCount() == 1
    page.combo_filtro_tipo.setCurrentIndex(
        page.combo_filtro_tipo.findData(1)
    )
    assert page.modelo.rowCount() == 0
    page.combo_filtro_tipo.setCurrentIndex(
        page.combo_filtro_tipo.findData(2)
    )
    page.combo_filtro_estado.setCurrentIndex(
        page.combo_filtro_estado.findData("Pendiente")
    )
    assert page.modelo.rowCount() == 0
    page.combo_filtro_estado.setCurrentIndex(
        page.combo_filtro_estado.findData("Entregada")
    )
    assert page.modelo.rowCount() == 1

    page.combo_filtro_anio.setCurrentIndex(0)
    page.combo_filtro_tipo.setCurrentIndex(0)
    page.combo_filtro_estado.setCurrentIndex(0)
    fila_tarea = next(
        fila
        for fila in range(page.modelo.rowCount())
        if page.modelo.record(fila).value("titulo") == "Tarea 2026"
    )
    page.tabla.selectRow(fila_tarea)
    monkeypatch.setattr(
        QMessageBox,
        "question",
        lambda *args, **kwargs: QMessageBox.StandardButton.Yes,
    )
    page.on_dialogo_eliminar()
    assert page.modelo.rowCount() == 1

    edit_dialog = DialogoActividad(page.modelo, page.tabla, fila=0)
    assert edit_dialog.line_inscripcion.text() == (
        "MAT101 - Matemática - Año 2025 - 1er Periodo - Seccion B - Aprobado"
    )
    edit_dialog.line_titulo.setText("Examen final")
    edit_dialog.on_aplicar()
    assert str(page.modelo.record(0).value("titulo")) == "Examen final"

    page.tabla.selectRow(0)
    page.on_dialogo_eliminar()
    assert page.modelo.rowCount() == 0

    bulk_dialog = DialogoActividad(page.modelo, page.tabla)
    bulk_dialog.inscripcion_id = 1
    bulk_dialog.line_inscripcion.setText("MAT101 - Matemática - Año 2025")
    bulk_dialog.line_titulo.setText("Actividad masiva")
    bulk_dialog.check_inicio.setChecked(True)
    bulk_dialog.date_inicio.setDate(QDate(2025, 5, 1))
    bulk_dialog.check_limite.setChecked(True)
    bulk_dialog.date_limite.setDate(QDate(2025, 5, 11))
    bulk_dialog.show()
    bulk_dialog.on_aplicar(continuar=True)
    assert page.modelo.rowCount() == 1
    assert bulk_dialog.isVisible()
    assert bulk_dialog.inscripcion_id == 1
    assert bulk_dialog.line_inscripcion.text() == "MAT101 - Matemática - Año 2025"
    assert bulk_dialog.line_titulo.text() == ""
    assert bulk_dialog.check_inicio.isChecked()
    assert bulk_dialog.check_limite.isChecked()
    assert bulk_dialog.date_inicio.date() == QDate(2025, 5, 1)
    assert bulk_dialog.date_limite.date() == QDate(2025, 5, 11)

    csv_path = tmp_path / "actividades.csv"
    csv_path.write_text(
        "titulo,tipo,fecha_inicio,fecha_limite,puntaje\n"
        "Actividad importada,EX,2025-06-01,2025-06-09,10\n"
        "Otra actividad,EX,,,\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(
        QFileDialog,
        "getOpenFileName",
        lambda *args, **kwargs: (str(csv_path), "Archivos CSV (*.csv)"),
    )
    monkeypatch.setattr(QMessageBox, "information", lambda *args, **kwargs: None)
    page.on_importar_csv()
    assert settings.value(actividades.CLAVE_UBICACION_IMPORTACION) == str(tmp_path)
    assert page.modelo.rowCount() == 3
    importada = next(
        page.modelo.record(fila)
        for fila in range(page.modelo.rowCount())
        if page.modelo.record(fila).value("titulo") == "Actividad importada"
    )
    assert importada.value("dias_desarrollo") == 8
    consulta_importada = QSqlQuery(db=page.modelo.database())
    assert consulta_importada.exec(
        "SELECT id_inscripcion FROM Actividad "
        "WHERE titulo IN ('Actividad importada', 'Otra actividad')"
    )
    assert consulta_importada.next()
    assert consulta_importada.value(0) == 1
    assert consulta_importada.next()
    assert consulta_importada.value(0) == 1

    csv_path.write_text(
        "titulo,tipo\nActividad válida,EX\nActividad inválida,DESCONOCIDO\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(QMessageBox, "warning", lambda *args, **kwargs: None)
    page.on_importar_csv()
    assert page.modelo.rowCount() == 3

    insertar_inscripcion = QSqlQuery(db=page.modelo.database())
    assert insertar_inscripcion.prepare(
        "INSERT INTO Inscripcion (id_asignatura) VALUES (:id_asignatura)"
    )
    insertar_inscripcion.bindValue(":id_asignatura", 2)
    assert insertar_inscripcion.exec(), insertar_inscripcion.lastError().text()
    insertar_actividad = QSqlQuery(db=page.modelo.database())
    assert insertar_actividad.prepare(
        "INSERT INTO Actividad (id_inscripcion, id_tipoactividad, titulo) "
        "VALUES (:id_inscripcion, 1, 'Actividad de Química')"
    )
    insertar_actividad.bindValue(
        ":id_inscripcion",
        insertar_inscripcion.lastInsertId(),
    )
    assert insertar_actividad.exec(), insertar_actividad.lastError().text()
    assert page.modelo.select()
    page._cargar_todas_las_filas()
    page.combo_filtro_asignatura.setCurrentIndex(
        page.combo_filtro_asignatura.findData(2)
    )
    assert page.modelo.rowCount() == 1
    indice_quimica = page.modelo_paginado.index(
        0,
        INDICES_COLUMNAS["id_inscripcion"],
    )
    opcion_quimica = QStyleOptionViewItem()
    page.tabla.itemDelegateForColumn(
        INDICES_COLUMNAS["id_inscripcion"]
    ).initStyleOption(opcion_quimica, indice_quimica)
    assert opcion_quimica.text == "QUI101 - Química"
    page.combo_filtro_asignatura.setCurrentIndex(0)

    insertar_actividades = QSqlQuery(db=page.modelo.database())
    assert insertar_actividades.prepare(
        "INSERT INTO Actividad (id_inscripcion, id_tipoactividad, titulo) "
        "VALUES (1, 1, :titulo)"
    )
    for numero in range(51):
        insertar_actividades.bindValue(":titulo", f"Actividad paginada {numero:02}")
        assert insertar_actividades.exec(), insertar_actividades.lastError().text()
    assert page.modelo.select()
    page._cargar_todas_las_filas()
    page._actualizar_paginacion()
    assert page.modelo.rowCount() >= 51, page.modelo.filter()
    assert page.modelo_paginado.rowCount() == 50
    assert page.label_pagina.text() == "Página 1 de 2"
    page.button_pagina_siguiente.click()
    assert page.modelo_paginado.rowCount() == 5
    assert page.label_pagina.text() == "Página 2 de 2"

    page.combo_filtro_asignatura.setCurrentIndex(
        page.combo_filtro_asignatura.findData(1)
    )
    page.line_buscar.setText("Actividad paginada 50")
    assert page.modelo.rowCount() == 1
    pagina_restaurada = Actividades()
    assert pagina_restaurada.line_buscar.text() == "Actividad paginada 50"
    assert pagina_restaurada.combo_filtro_asignatura.currentData() == 1
    assert pagina_restaurada.modelo.rowCount() == 1

    bulk_dialog.close()
    pagina_restaurada.modelo = None
    pagina_restaurada.deleteLater()
    del (
        add_dialog,
        bulk_dialog,
        edit_dialog,
        pagina_restaurada,
        picker,
        second_dialog,
        settings,
    )
    page.modelo = None
    page.deleteLater()
    aplicacion.processEvents()
    database.close()
    del database
    QSqlDatabase.removeDatabase(connection_name)
