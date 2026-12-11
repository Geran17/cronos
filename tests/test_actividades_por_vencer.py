import os
import sqlite3
from pathlib import Path
from uuid import uuid4

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QDate, Qt
from PySide6.QtSql import QSqlDatabase
from PySide6.QtWidgets import QApplication

from interfaz.pyside6.actividades_por_vencer import (
    cargar_actividades_por_vencer,
    describir_vencimiento,
)


def test_carga_actividades_vencidas_y_proximas(tmp_path):
    aplicacion = QApplication.instance() or QApplication([])
    schema_path = (
        Path(__file__).resolve().parents[1]
        / "scripts"
        / "estructura_db_singleton_estudiante.sql"
    )
    database_path = tmp_path / "vencimientos.db"
    hoy = QDate(2026, 12, 11)
    with sqlite3.connect(database_path) as connection:
        connection.executescript(schema_path.read_text(encoding="utf-8"))
        connection.execute(
            "INSERT INTO Asignatura (codigo, nombre, credito) VALUES (?, ?, ?)",
            ("INF101", "Programación", 4),
        )
        connection.execute(
            "INSERT INTO TipoActividad (nombre, prioridad) VALUES (?, ?)",
            ("Tarea", "alta"),
        )
        connection.execute(
            "INSERT INTO Inscripcion (id_asignatura, estado) VALUES (?, ?)",
            (1, "Cursando"),
        )
        actividades = (
            ("Atrasada", hoy.addDays(-1), "Pendiente", None),
            ("Entrega hoy", hoy, "Pendiente", None),
            ("Próxima", hoy.addDays(3), "Pendiente", None),
            ("Fuera del plazo", hoy.addDays(8), "Pendiente", None),
            ("Ya entregada", hoy, "Entregada", hoy),
            ("Marcada no entregada", hoy.addDays(-2), "No Entregada", None),
            ("No entregada futura", hoy.addDays(1), "No Entregada", None),
            ("Sin fecha", None, "Pendiente", None),
            ("Calificada", hoy, "Calificada", hoy),
        )
        connection.executemany(
            """
            INSERT INTO Actividad (
                id_inscripcion, id_tipoactividad, titulo, fecha_limite, estado,
                fecha_entrega
            ) VALUES (1, 1, ?, ?, ?, ?)
            """,
            [
                (
                    titulo,
                    (
                        fecha.toString(Qt.DateFormat.ISODate)
                        if fecha is not None
                        else None
                    ),
                    estado,
                    (
                        fecha_entrega.toString(Qt.DateFormat.ISODate)
                        if fecha_entrega is not None
                        else None
                    ),
                )
                for titulo, fecha, estado, fecha_entrega in actividades
            ],
        )

    connection_name = f"vencimientos-test-{uuid4()}"
    database = QSqlDatabase.addDatabase("QSQLITE", connection_name)
    database.setDatabaseName(str(database_path))
    assert database.open(), database.lastError().text()

    vencimientos = cargar_actividades_por_vencer(database, hoy)

    assert vencimientos is not None
    assert {actividad.titulo for actividad in vencimientos} == {
        "Atrasada",
        "Entrega hoy",
        "Próxima",
        "Marcada no entregada",
    }
    assert all(actividad.asignatura == "Programación" for actividad in vencimientos)
    assert all(actividad.tipo == "Tarea" for actividad in vencimientos)
    por_titulo = {actividad.titulo: actividad for actividad in vencimientos}
    assert describir_vencimiento(por_titulo["Atrasada"], hoy).startswith("Vencida hace")
    assert describir_vencimiento(por_titulo["Entrega hoy"], hoy).startswith("Vence hoy")

    database.close()
    QSqlDatabase.removeDatabase(connection_name)
    del database, aplicacion
