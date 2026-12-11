import os
import sqlite3
from datetime import date
from pathlib import Path
from uuid import uuid4

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtSql import QSqlDatabase, QSqlQuery
from PySide6.QtWidgets import QApplication

from interfaz.pyside6 import dashboard
from interfaz.pyside6.dashboard import Dashboard, TarjetaAsignaturas, TarjetaCarrera
from utilidades.configuraciones import clave_duracion_extendida


def test_dashboard_muestra_carreras(tmp_path, monkeypatch):
    aplicacion = QApplication.instance() or QApplication([])
    schema_path = (
        Path(__file__).resolve().parents[1]
        / "scripts"
        / "estructura_db_singleton_estudiante.sql"
    )
    database_path = tmp_path / "dashboard.db"
    with sqlite3.connect(database_path) as connection:
        connection.executescript(schema_path.read_text(encoding="utf-8"))
        connection.execute(
            "INSERT INTO Carrera (codigo, nombre, duracion, titulacion) VALUES (?, ?, ?, ?)",
            ("INF-2025", "Ingeniería Informática", 4, "Licenciatura"),
        )
        connection.execute(
            "INSERT INTO Carrera (codigo, nombre, duracion, titulacion) VALUES (?, ?, ?, ?)",
            ("MAT-2025", "Matemática", 5, "Licenciatura"),
        )
        connection.executemany(
            "INSERT INTO Asignatura (codigo, nombre, credito) VALUES (?, ?, ?)",
            [
                ("INF101", "Programación", 4),
                ("INF102", "Bases de datos", 3),
                ("MAT101", "Álgebra", 4),
            ],
        )
        connection.executemany(
            "INSERT INTO Malla_Curricular (id_carrera, id_asignatura) VALUES (?, ?)",
            [(1, 1), (1, 2), (2, 3)],
        )
        connection.executemany(
            "INSERT INTO Matricula (id_carrera, plan, ano_matriculacion) "
            "VALUES (?, ?, ?)",
            [(1, "Plan A", 2025), (2, "Plan B", 2024)],
        )
        connection.executemany(
            "INSERT INTO Inscripcion (id_asignatura, estado, semestre) VALUES (?, ?, ?)",
            [
                (1, "Aprobado", "1er Semestre"),
                (1, "Aprobado", "2do Semestre"),
                (2, "Cursando", "1er Semestre"),
                (3, "Aprobado", "1er Semestre"),
            ],
        )
        connection.execute(
            "INSERT INTO TipoActividad (nombre, prioridad) VALUES (?, ?)",
            ("Tarea", "media"),
        )
        connection.execute(
            """
            INSERT INTO Actividad (
                id_inscripcion, id_tipoactividad, titulo, fecha_limite, estado
            ) VALUES (3, 1, ?, ?, 'Pendiente')
            """,
            ("Entrega de trabajo", date.today().isoformat()),
        )

    connection_name = f"dashboard-test-{uuid4()}"
    database = QSqlDatabase.addDatabase("QSQLITE", connection_name)
    database.setDatabaseName(str(database_path))
    assert database.open(), database.lastError().text()
    monkeypatch.setattr(dashboard, "obtener_conexion", lambda: database)
    config_path = tmp_path / "crono.ini"
    settings = dashboard.QSettings(str(config_path), dashboard.QSettings.Format.IniFormat)
    monkeypatch.setattr(dashboard, "CONFIG_CRONO", config_path)

    page = Dashboard()

    assert page.layout() is page.layout_main
    assert page.lista_vencimientos.count() == 1
    actividad_vencimiento = page.lista_vencimientos.item(0)
    assert "Vence hoy" in actividad_vencimiento.text()
    assert "Entrega de trabajo" in actividad_vencimiento.text()
    actividades_abiertas = []
    page.solicitar_abrir_actividad.connect(actividades_abiertas.append)
    page.lista_vencimientos.itemClicked.emit(actividad_vencimiento)
    assert actividades_abiertas == [1]
    assert page.layout_dashboard.count() == 4
    tarjeta = page.layout_dashboard.itemAt(0).widget()
    assert tarjeta.label_carrera.text() == "Ingeniería Informática"
    assert tarjeta.label_codigo.text() == "Código:"
    assert tarjeta.valor_codigo.text() == "INF-2025"
    assert tarjeta.label_titulacion.text() == "Titulación:"
    assert tarjeta.valor_titulacion.text() == "Licenciatura"
    assert tarjeta.label_duracion.text() == "Duración (años):"
    assert tarjeta.valor_duracion.text() == "4"
    assert tarjeta.label_plan.text() == "Plan:"
    assert tarjeta.valor_plan.text() == "Plan A"
    assert tarjeta.label_matriculacion.text() == "Año de matriculación:"
    assert tarjeta.valor_matriculacion.text() == "2025"
    assert tarjeta.valor_duracion_extendida.text() == "0"
    assert tarjeta.valor_codigo.alignment() & Qt.AlignmentFlag.AlignRight
    assert TarjetaCarrera({"nombre": "Carrera"}).valor_duracion_extendida.text() == "0"
    tarjeta_asignaturas = page.tarjeta_asigantura
    assert tarjeta_asignaturas.layout() is not None
    assert tarjeta_asignaturas.resumen_por_carrera[1].text() == "1 de 2"
    assert tarjeta_asignaturas.barras_por_carrera[1].value() == 50
    assert tarjeta_asignaturas.resumen_por_carrera[2].text() == "1 de 1"
    assert tarjeta_asignaturas.barras_por_carrera[2].value() == 100

    anio_actual = date.today().year
    plazo_base = TarjetaCarrera(
        {
            "nombre": "Carrera",
            "duracion": 4,
            "duracion_extendida": 2,
            "matriculacion": anio_actual - 2,
        }
    )
    assert plazo_base.barra_progreso_duracion.value() == 50
    assert plazo_base.barra_progreso_extendida.value() == 0
    assert "Quedan 2 años" in plazo_base.label_progreso_duracion.text()

    plazo_extendido = TarjetaCarrera(
        {
            "nombre": "Carrera",
            "duracion": 4,
            "duracion_extendida": 2,
            "matriculacion": anio_actual - 5,
        }
    )
    assert plazo_extendido.barra_progreso_duracion.value() == 100
    assert plazo_extendido.barra_progreso_extendida.value() == 50
    assert "Queda 1 año" in plazo_extendido.label_progreso_extendida.text()

    settings.setValue(clave_duracion_extendida(1), 3)
    settings.sync()
    pagina_configurada = Dashboard()
    tarjeta_configurada = pagina_configurada.layout_dashboard.itemAt(0).widget()
    assert tarjeta_configurada.valor_duracion_extendida.text() == "3"

    eliminar_matriculas = QSqlQuery(db=database)
    assert eliminar_matriculas.exec("DELETE FROM Matricula")
    tarjeta_vacia = TarjetaAsignaturas()
    assert tarjeta_vacia.layout_grid.itemAtPosition(1, 0).widget().text() == (
        "No hay carreras registradas."
    )

    database.close()
    QSqlDatabase.removeDatabase(connection_name)
    del page, pagina_configurada, tarjeta_vacia, database, aplicacion
