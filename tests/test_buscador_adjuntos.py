import os
from pathlib import Path
from uuid import uuid4

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtSql import QSqlDatabase, QSqlQuery
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from interfaz.pyside6 import buscador_adjuntos
from interfaz.pyside6.adjuntos import RepositorioAdjuntos
from interfaz.pyside6.buscador_adjuntos import BuscadorAdjuntos


@pytest.fixture
def entorno_buscador(tmp_path, monkeypatch):
    aplicacion = QApplication.instance() or QApplication([])
    nombre_conexion = f"buscador-adjuntos-{uuid4()}"
    conexion = QSqlDatabase.addDatabase("QSQLITE", nombre_conexion)
    conexion.setDatabaseName(str(tmp_path / "buscador.db"))
    assert conexion.open(), conexion.lastError().text()

    consultas = (
        "CREATE TABLE Asignatura ("
        "id_asignatura INTEGER PRIMARY KEY, codigo TEXT, nombre TEXT)",
        "CREATE TABLE Inscripcion ("
        "id_inscripcion INTEGER PRIMARY KEY, id_asignatura INTEGER)",
        "CREATE TABLE Actividad ("
        "id_actividad INTEGER PRIMARY KEY, id_inscripcion INTEGER, titulo TEXT)",
        "CREATE TABLE ArchivoAdjunto ("
        "id_adjunto INTEGER PRIMARY KEY AUTOINCREMENT, "
        "ruta_relativa TEXT NOT NULL UNIQUE, nombre TEXT NOT NULL)",
        "CREATE TABLE ActividadAdjunto ("
        "id_actividad INTEGER NOT NULL, id_adjunto INTEGER NOT NULL, "
        "comentario TEXT NOT NULL DEFAULT '', "
        "PRIMARY KEY (id_actividad, id_adjunto))",
        "INSERT INTO Asignatura VALUES (1, 'MAT101', 'Matemática')",
        "INSERT INTO Inscripcion VALUES (1, 1)",
        "INSERT INTO Actividad VALUES (1, 1, 'Informe'), (2, 1, 'Tarea')",
    )
    for sql in consultas:
        consulta = QSqlQuery(conexion)
        assert consulta.exec(sql), consulta.lastError().text()

    directorio_base = tmp_path / "archivos"
    monkeypatch.setattr(
        buscador_adjuntos,
        "CONFIG_CRONO",
        tmp_path / "crono.ini",
    )
    monkeypatch.setattr(
        buscador_adjuntos,
        "crear_repositorio_adjuntos",
        lambda _conexion: RepositorioAdjuntos(conexion, directorio_base),
    )
    monkeypatch.setattr(
        "interfaz.pyside6.adjuntos.auxiliares.generar_rutas_actividad",
        lambda id_actividad: [Path(f"Actividad/{id_actividad}")],
    )
    repositorio = RepositorioAdjuntos(conexion, directorio_base)
    yield aplicacion, conexion, repositorio, directorio_base
    conexion.close()


def test_buscador_muestra_metadatos_y_filtra_por_actividad(
    entorno_buscador,
    tmp_path,
):
    _, conexion, repositorio, directorio_base = entorno_buscador
    origen = tmp_path / "informe.pdf"
    origen.write_bytes(b"x" * 1536)
    id_adjunto = repositorio.agregar(1, origen)
    repositorio.clonar(id_adjunto, [2])

    buscador = BuscadorAdjuntos(conexion)

    assert buscador.tabla.rowCount() == 2
    assert buscador.tabla.horizontalHeaderItem(0).text() == "Archivo"
    assert buscador.tabla.horizontalHeaderItem(1).text() == "Tamaño"
    assert buscador.tabla.horizontalHeaderItem(2).text() == "Fecha de creación"
    assert buscador.tabla.horizontalHeaderItem(3).text() == "Fecha de modificación"
    assert buscador.tabla.item(0, 0).text() == "informe.pdf"
    assert buscador.tabla.item(0, 1).text() == "1.5 KB"
    assert buscador.tabla.item(0, 3).text() != "No disponible"
    assert buscador.tabla.item(0, 5).text() == "MAT101 - Matemática"
    assert (directorio_base / buscador.tabla.item(0, 6).text()).is_file()

    buscador.line_buscar.setText("tarea")

    assert sum(
        not buscador.tabla.isRowHidden(fila)
        for fila in range(buscador.tabla.rowCount())
    ) == 1
    assert buscador.etiqueta_estado.text() == "1 de 2 asociaciones"

    buscador.line_buscar.clear()
    buscador.tabla.selectRow(0)
    menu = buscador._crear_menu_contextual()
    assert menu is not None
    acciones = menu.actions()
    acciones_por_nombre = {accion.text(): accion for accion in acciones}
    assert acciones_por_nombre["Abrir"].isEnabled()
    assert acciones_por_nombre["Copiar a carpeta…"].isEnabled()
    assert not acciones_por_nombre["Localizar archivo…"].isEnabled()
    assert acciones_por_nombre["Quitar asociación de la actividad"].isEnabled()


def test_buscador_abre_el_archivo_seleccionado_con_el_sistema(
    entorno_buscador,
    tmp_path,
    monkeypatch,
):
    _, conexion, repositorio, directorio_base = entorno_buscador
    origen = tmp_path / "documento.txt"
    origen.write_text("contenido", encoding="utf-8")
    repositorio.agregar(1, origen)
    buscador = BuscadorAdjuntos(conexion)
    buscador.tabla.selectRow(0)
    urls_abiertas = []
    monkeypatch.setattr(
        buscador_adjuntos.QDesktopServices,
        "openUrl",
        lambda url: urls_abiertas.append(url) or True,
    )

    buscador._abrir()

    assert len(urls_abiertas) == 1
    assert urls_abiertas[0].toLocalFile() == str(
        directorio_base / buscador.tabla.item(0, 6).text()
    )


def test_buscador_deja_archivos_faltantes_disponibles_para_localizar(
    entorno_buscador,
    tmp_path,
):
    _, conexion, repositorio, _ = entorno_buscador
    origen = tmp_path / "movido.txt"
    origen.write_text("contenido", encoding="utf-8")
    repositorio.agregar(1, origen)
    archivo_registrado = repositorio.ruta_archivo(1)
    archivo_registrado.unlink()

    buscador = BuscadorAdjuntos(conexion)

    assert buscador.tabla.rowCount() == 1
    assert buscador.tabla.item(0, 1).text() == "No disponible"
    assert buscador.tabla.item(0, 0).foreground().color().name() == "#ff0000"


def test_localizar_adjunto_persiste_la_ubicacion_seleccionada(
    entorno_buscador,
    tmp_path,
    monkeypatch,
):
    _, conexion, repositorio, _ = entorno_buscador
    origen = tmp_path / "faltante.txt"
    origen.write_text("contenido", encoding="utf-8")
    repositorio.agregar(1, origen)
    repositorio.ruta_archivo(1).unlink()

    ruta_movida = tmp_path / "movidos" / "faltante.txt"
    ruta_movida.parent.mkdir()
    ruta_movida.write_text("contenido", encoding="utf-8")
    buscador = BuscadorAdjuntos(conexion)
    buscador.tabla.selectRow(0)
    monkeypatch.setattr(
        buscador_adjuntos.QFileDialog,
        "getOpenFileName",
        lambda *_args: (str(ruta_movida), ""),
    )

    buscador._localizar()

    configuracion = QSettings(
        str(tmp_path / "crono.ini"),
        QSettings.Format.IniFormat,
    )
    assert configuracion.value(
        buscador_adjuntos.CLAVE_UBICACION_LOCALIZAR
    ) == str(ruta_movida.parent)
    assert repositorio.ruta_archivo(1).is_file()
