import os
import sqlite3
from pathlib import Path
from uuid import uuid4

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QDate
from PySide6.QtGui import QColor
from PySide6.QtSql import QSqlDatabase
from PySide6.QtWidgets import QApplication, QDialog, QLabel

from interfaz.pyside6 import calendario as modulo_calendario
from interfaz.pyside6.calendario import (
    Calendario,
    DialogoColoresCalendario,
    EventoCalendario,
    exportar_eventos_icalendar,
    serializar_eventos_icalendar,
)


@pytest.fixture
def entorno_calendario(tmp_path, monkeypatch):
    aplicacion = QApplication.instance() or QApplication([])
    monkeypatch.setattr(
        modulo_calendario,
        "CONFIG_CRONO",
        tmp_path / "crono.ini",
    )
    schema_path = (
        Path(__file__).resolve().parents[1]
        / "scripts"
        / "estructura_db_singleton_estudiante.sql"
    )
    ruta_db = tmp_path / "calendario.db"
    with sqlite3.connect(ruta_db) as conexion:
        conexion.executescript(schema_path.read_text(encoding="utf-8"))
        conexion.execute(
            "INSERT INTO Facultad (nombre, siglas) VALUES (?, ?)",
            ("Facultad de Ciencias", "FC"),
        )
        conexion.execute(
            "INSERT INTO TipoActividad (nombre, siglas) VALUES (?, ?)",
            ("Trabajo práctico", "TP"),
        )
        conexion.execute(
            "INSERT INTO Asignatura (codigo, nombre, credito) VALUES (?, ?, ?)",
            ("MAT101", "Matemática", 4),
        )
        conexion.execute(
            "INSERT INTO Inscripcion "
            "(id_asignatura, estado) VALUES (1, 'Cursando')"
        )

        mes_futuro = QDate.currentDate().addMonths(2)
        dia = min(10, mes_futuro.daysInMonth())
        fecha_evento = QDate(mes_futuro.year(), mes_futuro.month(), dia)
        fecha_academica_inicio = fecha_evento.addDays(-1)
        fecha_academica_fin = fecha_evento.addDays(2)
        fecha_actividad_inicio = fecha_evento
        fecha_actividad_fin = fecha_evento.addDays(3)

        conexion.execute(
            "INSERT INTO Calendario_Academico "
            "(id_facultad, periodo_academico, actividad, fecha_inicio, fecha_fin) "
            "VALUES (1, '2027-1', 'Semana de clases', ?, ?)",
            (
                fecha_academica_inicio.toString("yyyy-MM-dd"),
                fecha_academica_fin.toString("yyyy-MM-dd"),
            ),
        )
        conexion.execute(
            "INSERT INTO Calendario_Institucional "
            "(id_facultad, fecha_inicio, descripcion, tipo_evento) "
            "VALUES (1, ?, 'Feriado', 'Feriado')",
            (fecha_evento.toString("yyyy-MM-dd"),),
        )
        conexion.execute(
            "INSERT INTO Actividad "
            "(id_inscripcion, id_tipoactividad, titulo, fecha_inicio, fecha_limite, estado) "
            "VALUES (1, 1, 'Informe pendiente', ?, ?, 'Pendiente')",
            (
                fecha_actividad_inicio.toString("yyyy-MM-dd"),
                fecha_actividad_fin.toString("yyyy-MM-dd"),
            ),
        )
        conexion.execute(
            "INSERT INTO Actividad "
            "(id_inscripcion, id_tipoactividad, titulo, fecha_inicio, fecha_limite, estado) "
            "VALUES (1, 1, 'Informe entregado', ?, ?, 'Entregada')",
            (
                fecha_evento.toString("yyyy-MM-dd"),
                fecha_evento.toString("yyyy-MM-dd"),
            ),
        )
        conexion.execute(
            "INSERT INTO Actividad "
            "(id_inscripcion, id_tipoactividad, titulo, fecha_entrega, estado) "
            "VALUES (1, 1, 'Entrega sin fecha planificada', ?, 'Entregada')",
            (fecha_evento.toString("yyyy-MM-dd"),),
        )

        fecha_vencida_inicio = QDate.currentDate().addDays(-24)
        fecha_vencida_fin = QDate.currentDate().addDays(-20)
        conexion.execute(
            "INSERT INTO Actividad "
            "(id_inscripcion, id_tipoactividad, titulo, fecha_inicio, fecha_limite, estado) "
            "VALUES (1, 1, 'Informe vencido', ?, ?, 'Pendiente')",
            (
                fecha_vencida_inicio.toString("yyyy-MM-dd"),
                fecha_vencida_fin.toString("yyyy-MM-dd"),
            ),
        )

    nombre_conexion = f"calendario-test-{uuid4()}"
    conexion_qt = QSqlDatabase.addDatabase("QSQLITE", nombre_conexion)
    conexion_qt.setDatabaseName(str(ruta_db))
    assert conexion_qt.open(), conexion_qt.lastError().text()
    yield aplicacion, conexion_qt, fecha_evento, fecha_vencida_inicio
    conexion_qt.close()


def _eventos_por_nombre(calendario):
    return {
        calendario.tabla_eventos.item(fila, 0).text(): fila
        for fila in range(calendario.tabla_eventos.rowCount())
    }


def test_calendario_marca_eventos_y_filtra_mes_y_dia(entorno_calendario):
    _, conexion, fecha_evento, _ = entorno_calendario
    calendario = Calendario(conexion)
    calendario.calendario.setCurrentPage(
        fecha_evento.year(),
        fecha_evento.month(),
    )

    assert calendario.etiqueta_contexto.text().startswith("Eventos del mes:")
    assert calendario.tabla_eventos.rowCount() == 5
    assert calendario.calendario.dateTextFormat(fecha_evento).background().color().name() == (
        "#e6d5f5"
    )
    assert calendario.calendario.dateTextFormat(
        fecha_evento.addDays(-1)
    ).background().color().name() == "#cce8d2"

    calendario._mostrar_eventos_del_dia(fecha_evento)
    eventos = _eventos_por_nombre(calendario)
    assert set(eventos) == {
        "Semana de clases",
        "Feriado",
        "Informe pendiente",
        "Informe entregado",
        "Entrega sin fecha planificada",
    }
    assert calendario.tabla_eventos.item(eventos["Informe pendiente"], 1).text() == (
        "Matemática"
    )
    assert calendario.tabla_eventos.item(eventos["Informe pendiente"], 3).text() == (
        "3 días"
    )
    assert calendario.tabla_eventos.item(eventos["Informe entregado"], 1).text() == (
        "Matemática"
    )
    assert calendario.tabla_eventos.item(eventos["Informe entregado"], 3).text() == (
        "Finalizado"
    )
    assert calendario.tabla_eventos.item(eventos["Feriado"], 1).text() == "—"
    assert calendario.tabla_eventos.item(
        eventos["Entrega sin fecha planificada"],
        3,
    ).text() == "Finalizado"
    detalles_institucional = dict(
        next(
            evento.detalles
            for evento in calendario.eventos_mes
            if evento.nombre == "Feriado"
        )
    )
    detalles_academico = dict(
        next(
            evento.detalles
            for evento in calendario.eventos_mes
            if evento.nombre == "Semana de clases"
        )
    )
    assert detalles_institucional["Facultad"] == "FC"
    assert detalles_institucional["Tipo de evento"] == "Feriado"
    assert detalles_academico["Período académico"] == "2027-1"
    assert detalles_academico["Facultad"] == "FC"

    calendario._mostrar_eventos_del_dia(fecha_evento.addDays(3))
    assert set(_eventos_por_nombre(calendario)) == {
        "Informe pendiente",
    }


def test_exporta_eventos_del_mes_a_icalendar(entorno_calendario, monkeypatch):
    _, conexion, fecha_evento, _ = entorno_calendario
    calendario = Calendario(conexion)
    calendario.calendario.setCurrentPage(fecha_evento.year(), fecha_evento.month())
    exportaciones = []
    monkeypatch.setattr(
        modulo_calendario,
        "exportar_eventos_icalendar",
        lambda padre, eventos, inicio: exportaciones.append(
            (padre, eventos, inicio)
        ),
    )

    calendario.boton_exportar.click()

    assert exportaciones == [
        (
            calendario,
            calendario.eventos_mes,
            QDate(fecha_evento.year(), fecha_evento.month(), 1),
        )
    ]


def test_serializa_eventos_como_icalendar_con_fechas_exclusivas_y_escapado():
    evento = EventoCalendario(
        42,
        "Parcial, final; revisión\\extra\nsegunda línea",
        "Examen",
        "actividad",
        QDate(2026, 12, 31),
        QDate(2027, 1, 2),
        asignatura="Matemática",
    )

    contenido = serializar_eventos_icalendar([evento])
    lineas = contenido.rstrip("\r\n").split("\r\n")

    assert lineas[0] == "BEGIN:VCALENDAR"
    assert "PRODID:-//Cronos//Calendario//ES" in lineas
    assert "DTSTART;VALUE=DATE:20261231" in lineas
    assert "DTEND;VALUE=DATE:20270103" in lineas
    assert any(linea.startswith("SUMMARY:Parcial\\, final\\;") for linea in lineas)
    assert all(len(linea.encode("utf-8")) <= 75 for linea in lineas)
    assert contenido.endswith("END:VCALENDAR\r\n")


def test_exporta_archivo_icalendar_y_agrega_extension(
    tmp_path,
    monkeypatch,
):
    destino = tmp_path / "eventos"
    mensajes = []
    monkeypatch.setattr(
        modulo_calendario.QFileDialog,
        "getSaveFileName",
        lambda *_args: (str(destino), ""),
    )
    monkeypatch.setattr(
        modulo_calendario.QMessageBox,
        "information",
        lambda *args: mensajes.append(args),
    )
    evento = EventoCalendario(
        1,
        "Feriado",
        "Feriado",
        "institucional",
        QDate(2026, 12, 25),
        QDate(2026, 12, 25),
    )

    exportar_eventos_icalendar(
        None,
        [evento],
        QDate(2026, 12, 1),
    )

    ruta_exportada = destino.with_suffix(".ics")
    assert b"SUMMARY:Feriado\r\n" in ruta_exportada.read_bytes()
    assert len(mensajes) == 1


def test_menu_contextual_muestra_ficha_y_envia_acciones(
    entorno_calendario,
    monkeypatch,
):
    _, conexion, fecha_evento, _ = entorno_calendario
    calendario = Calendario(conexion)
    calendario.calendario.setCurrentPage(
        fecha_evento.year(),
        fecha_evento.month(),
    )
    evento = next(
        evento
        for evento in calendario.eventos_mes
        if evento.nombre == "Informe pendiente"
    )

    menu = calendario._crear_menu_contextual(evento)
    acciones = {accion.text(): accion for accion in menu.actions()}
    assert "Ver ficha del evento" in acciones
    assert "Editar en su módulo" in acciones
    assert "Agregar evento" in acciones
    assert not acciones["Ver ficha del evento"].icon().isNull()
    assert not acciones["Editar en su módulo"].icon().isNull()
    assert not acciones["Agregar evento"].icon().isNull()
    assert not acciones["Agregar evento"].menu().actions()[0].icon().isNull()

    dialogo_ficha = calendario._crear_dialogo_ficha(evento)
    detalles_ficha = [
        etiqueta.text() for etiqueta in dialogo_ficha.findChildren(QLabel)
    ]
    assert "Asignatura:" in detalles_ficha
    assert "MAT101 - Matemática" in detalles_ficha
    assert "Tipo de actividad:" in detalles_ficha
    assert "Trabajo práctico" in detalles_ficha

    ediciones = []
    altas = []
    calendario.solicitar_edicion.connect(
        lambda fuente, id_evento: ediciones.append((fuente, id_evento))
    )
    calendario.solicitar_agregar.connect(altas.append)
    acciones["Editar en su módulo"].trigger()
    acciones["Agregar evento"].menu().actions()[0].trigger()
    assert ediciones == [("actividad", 1)]
    assert altas == ["institucional"]


def test_calendario_incluye_actividades_vencidas_como_finalizadas(
    entorno_calendario,
):
    _, conexion, _, fecha_vencida = entorno_calendario
    calendario = Calendario(conexion)
    calendario.calendario.setCurrentPage(
        fecha_vencida.year(),
        fecha_vencida.month(),
    )

    eventos = _eventos_por_nombre(calendario)
    assert "Informe vencido" in eventos
    assert calendario.tabla_eventos.item(eventos["Informe vencido"], 1).text() == (
        "Matemática"
    )
    assert calendario.tabla_eventos.item(eventos["Informe vencido"], 3).text() == (
        "Finalizado"
    )


def test_colores_de_eventos_se_configuran_y_persisten(
    entorno_calendario,
    monkeypatch,
    tmp_path,
):
    _, conexion, fecha_evento, _ = entorno_calendario
    monkeypatch.setattr(
        modulo_calendario,
        "CONFIG_CRONO",
        tmp_path / "crono.ini",
    )
    calendario = Calendario(conexion)
    calendario.calendario.setCurrentPage(
        fecha_evento.year(),
        fecha_evento.month(),
    )
    dialogo = DialogoColoresCalendario()
    dialogo.colores["institucional"] = QColor("#123456")
    dialogo.colores["academico"] = QColor("#234567")
    dialogo.colores["actividad"] = QColor("#345678")
    dialogo.colores["combinado"] = QColor("#456789")
    dialogo._guardar()

    assert dialogo.result() == QDialog.DialogCode.Accepted
    calendario.actualizar_colores()
    assert calendario.calendario.dateTextFormat(
        fecha_evento
    ).background().color().name() == "#456789"
    assert calendario.calendario.dateTextFormat(
        fecha_evento.addDays(-1)
    ).background().color().name() == "#234567"
    assert "#123456" in calendario.findChild(
        QLabel,
        "Leyenda_institucional",
    ).styleSheet()
