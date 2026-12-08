import os
import sqlite3
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication
from PySide6.QtSql import QSqlDatabase

from interfaz.pyside6 import auxiliares


@pytest.fixture
def base_datos(tmp_path, monkeypatch):
    aplicacion = QApplication.instance() or QApplication([])
    ruta_db = tmp_path / "cronos.db"
    with sqlite3.connect(ruta_db) as conexion:
        conexion.executescript(
            """
            CREATE TABLE Carrera (
                id_carrera INTEGER PRIMARY KEY,
                nombre TEXT NOT NULL
            );
            CREATE TABLE Matricula (
                id_carrera INTEGER NOT NULL,
                plan TEXT
            );
            CREATE TABLE Inscripcion (
                id_inscripcion INTEGER PRIMARY KEY,
                id_asignatura INTEGER NOT NULL,
                fecha_inscripcion TEXT,
                periodo TEXT,
                seccion TEXT
            );
            CREATE TABLE Asignatura (
                id_asignatura INTEGER PRIMARY KEY,
                codigo TEXT NOT NULL,
                nombre TEXT NOT NULL
            );
            CREATE TABLE TipoActividad (
                id_tipoactividad INTEGER PRIMARY KEY,
                siglas TEXT,
                nombre TEXT NOT NULL
            );
            CREATE TABLE Malla_Curricular (
                id_carrera INTEGER NOT NULL,
                id_asignatura INTEGER NOT NULL,
                semestre INTEGER
            );
            CREATE TABLE Actividad (
                id_actividad INTEGER PRIMARY KEY,
                id_inscripcion INTEGER NOT NULL,
                id_tipoactividad INTEGER NOT NULL,
                titulo TEXT NOT NULL
            );
            INSERT INTO Asignatura (id_asignatura, codigo, nombre)
                VALUES (1, 'INF100', 'Introducción / a Informática');
            INSERT INTO Carrera (id_carrera, nombre)
                VALUES (1, 'Ingeniería / Informática');
            INSERT INTO TipoActividad (nombre, siglas)
                VALUES ('Tarea escrita', 'TE');
            INSERT INTO Malla_Curricular (id_carrera, id_asignatura, semestre)
                VALUES (1, 1, 1);
            INSERT INTO Matricula (id_carrera, plan)
                VALUES (1, 'Plan A');
            INSERT INTO Inscripcion (
                id_asignatura, fecha_inscripcion, periodo, seccion
            ) VALUES (1, '2025-03-10', '1er Periodo', NULL);
            INSERT INTO Actividad (id_inscripcion, id_tipoactividad, titulo)
                VALUES (1, 1, 'Entrega: capítulo 1');
            """
        )

    monkeypatch.setattr(auxiliares, "BASE_DATOS_CRONO", ruta_db)
    if QSqlDatabase.contains(auxiliares.NOMBRE_CONEXION):
        conexion = QSqlDatabase.database(auxiliares.NOMBRE_CONEXION)
        conexion.close()
    else:
        conexion = QSqlDatabase.addDatabase("QSQLITE", auxiliares.NOMBRE_CONEXION)
    conexion.setDatabaseName(str(ruta_db))
    assert conexion.open(), conexion.lastError().text()

    yield ruta_db

    conexion.close()
    del conexion, aplicacion


def test_obtener_conexion_reutiliza_la_conexion_compartida(base_datos):
    primera = auxiliares.obtener_conexion()
    segunda = auxiliares.obtener_conexion()

    assert primera is not None
    assert primera.isOpen()
    assert segunda.connectionName() == primera.connectionName()
    assert segunda.databaseName() == str(base_datos)


def test_obtener_conexion_devuelve_none_si_no_existe_la_base(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(auxiliares, "BASE_DATOS_CRONO", tmp_path / "inexistente.db")

    assert auxiliares.obtener_conexion() is None


def test_conectar_modelo_usa_la_conexion_compartida(base_datos):
    modelo = auxiliares.conectar_modelo()

    assert modelo is not None
    assert modelo.database().connectionName() == auxiliares.NOMBRE_CONEXION


def test_obtener_estructura_actividad_devuelve_datos_y_valores_por_defecto(
    base_datos,
):
    estructura = auxiliares.obtener_estructura_actividad(1)

    assert estructura == [
        {
            "carrera": "Ingeniería / Informática",
            "plan": "Plan A",
            "ano": "2025",
            "periodo": "1er Periodo",
            "codigo": "INF100",
            "asignatura": "Introducción / a Informática",
            "seccion": "Unica",
            "siglas": "TE",
            "tipo_actividad": "Tarea escrita",
            "actividad": "Entrega: capítulo 1",
        }
    ]


@pytest.mark.parametrize("id_actividad", [0, None])
def test_obtener_estructura_actividad_ignora_ids_invalidos(id_actividad):
    assert auxiliares.obtener_estructura_actividad(id_actividad) == []


def test_generar_rutas_actividad_incluye_toda_la_estructura_de_carpetas(
    base_datos,
):
    assert auxiliares.generar_rutas_actividad(1) == [
        Path("Ingeniería  Informática - Plan A")
        / "2025"
        / "1er Periodo"
        / "INF100 - Introducción  a Informática - Unica"
        / "TE - Tarea escrita"
        / "Entrega capítulo 1"
    ]


@pytest.mark.parametrize("id_actividad", [0, None])
def test_generar_rutas_actividad_ignora_ids_invalidos(id_actividad):
    assert auxiliares.generar_rutas_actividad(id_actividad) == []


@pytest.mark.parametrize(
    ("texto", "reemplazo", "esperado"),
    [
        ("Carpeta: final/2025", "", "Carpeta final2025"),
        ("Carpeta: final/2025", " ", "Carpeta  final 2025"),
        ("Control\x01nombre", "-", "Control-nombre"),
    ],
)
def test_limpiar_cadena_reemplaza_caracteres_invalidos(
    texto,
    reemplazo,
    esperado,
):
    assert auxiliares.limpiar_cadena(texto, reemplazo) == esperado


def test_limpiar_cadena_rechaza_valores_que_no_son_texto():
    with pytest.raises(TypeError, match="cadena de texto"):
        auxiliares.limpiar_cadena(123)
