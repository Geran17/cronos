import os
import sqlite3
from pathlib import Path
from uuid import uuid4

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtSql import QSqlDatabase, QSqlRelationalTableModel, QSqlRelation
from PySide6.QtWidgets import QApplication, QMessageBox, QTableView

from interfaz.pyside6.prerequisitos import DialogoPrerequisito


def test_dialogo_prerequisitos_aisla_asociaciones_por_carrera(
    tmp_path,
    monkeypatch,
):
    aplicacion = QApplication.instance() or QApplication([])
    schema_path = (
        Path(__file__).resolve().parents[1]
        / "scripts"
        / "estructura_db_singleton_estudiante.sql"
    )
    database_path = tmp_path / "prerequisitos.db"
    with sqlite3.connect(database_path) as connection:
        connection.executescript(schema_path.read_text(encoding="utf-8"))
        connection.executescript(
            """
            INSERT INTO Facultad (id_facultad, nombre, siglas)
                VALUES (1, 'Facultad', 'FAC');
            INSERT INTO Carrera (id_carrera, id_facultad, codigo, nombre)
                VALUES (1, 1, 'CARR1', 'Carrera uno'), (2, 1, 'CARR2', 'Carrera dos');
            INSERT INTO Asignatura (id_asignatura, codigo, nombre, credito)
                VALUES
                    (1, 'ASIG1', 'Asignatura uno', 3),
                    (2, 'ASIG2', 'Asignatura dos', 3);
            INSERT INTO Malla_Curricular (id_carrera, id_asignatura)
                VALUES (1, 1), (1, 2), (2, 1), (2, 2);
            INSERT INTO Prerequisito (id_asignatura, id_prerequisito, id_carrera)
                VALUES (2, 1, 1);
            """
        )

    connection_name = f"prerequisitos-test-{uuid4()}"
    database = QSqlDatabase.addDatabase("QSQLITE", connection_name)
    database.setDatabaseName(str(database_path))
    assert database.open(), database.lastError().text()

    modelo = QSqlRelationalTableModel(db=database)
    modelo.setTable("Prerequisito")
    modelo.setRelation(0, QSqlRelation("Asignatura", "id_asignatura", "nombre"))
    modelo.setRelation(1, QSqlRelation("Asignatura", "id_asignatura", "nombre"))
    modelo.setRelation(2, QSqlRelation("Carrera", "id_carrera", "nombre"))
    assert modelo.select(), modelo.lastError().text()
    tabla = QTableView()
    dialogo = DialogoPrerequisito(modelo, tabla)

    assert dialogo._crear_ciclo(1, 1, 2)
    assert not dialogo._crear_ciclo(2, 1, 2)

    dialogo.combo_carreras.setCurrentIndex(1)
    asignatura_requerida = next(
        indice
        for indice in range(dialogo.lista_asignaturas.count())
        if dialogo.lista_asignaturas.item(indice).data(Qt.ItemDataRole.UserRole) == 1
    )
    dialogo.lista_asignaturas.setCurrentRow(asignatura_requerida)
    prerequisito = next(
        dialogo.lista_prerequisitos.item(indice)
        for indice in range(dialogo.lista_prerequisitos.count())
        if dialogo.lista_prerequisitos.item(indice).data(Qt.ItemDataRole.UserRole) == 2
    )
    prerequisito.setCheckState(Qt.CheckState.Checked)
    monkeypatch.setattr(QMessageBox, "information", lambda *_args: None)
    dialogo.on_asociar()

    with sqlite3.connect(database_path) as connection:
        relaciones = connection.execute(
            "SELECT id_asignatura, id_prerequisito, id_carrera "
            "FROM Prerequisito ORDER BY id_carrera"
        ).fetchall()
    assert relaciones == [(2, 1, 1), (1, 2, 2)]

    database.close()
    del dialogo, modelo, tabla
    QSqlDatabase.removeDatabase(connection_name)
    del database, aplicacion
