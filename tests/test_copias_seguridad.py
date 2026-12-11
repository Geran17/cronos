import sqlite3
import zipfile
from pathlib import Path

import pytest
from PySide6.QtCore import QSettings

from utilidades.copias_seguridad import (
    ErrorCopiaSeguridad,
    aplicar_restauracion_pendiente,
    crear_respaldo,
    leer_metadatos_respaldo,
    preparar_restauracion,
)


def _crear_estado_configuracion(directorio: Path, adjuntos: Path):
    directorio.mkdir(parents=True)
    ruta_db = directorio / "test_cronos.db"
    with sqlite3.connect(ruta_db) as db:
        db.executescript("""
            CREATE TABLE Facultad (id INTEGER PRIMARY KEY, nombre TEXT);
            CREATE TABLE Actividad (id INTEGER PRIMARY KEY, titulo TEXT);
            INSERT INTO Facultad (nombre) VALUES ('Facultad inicial');
            INSERT INTO Actividad (titulo) VALUES ('Actividad inicial');
            """)

    ruta_configuracion = directorio / "crono.ini"
    configuracion = QSettings(
        str(ruta_configuracion),
        QSettings.Format.IniFormat,
    )
    configuracion.setValue("Organizacion/ruta", str(adjuntos))
    configuracion.sync()
    return ruta_db, ruta_configuracion


def test_restaurar_respaldo_recupera_datos_configuracion_y_adjuntos(tmp_path):
    directorio_configuracion = tmp_path / "config"
    adjuntos = tmp_path / "adjuntos"
    adjuntos.mkdir()
    archivo_adjunto = adjuntos / "Asignatura" / "tarea.pdf"
    archivo_adjunto.parent.mkdir()
    archivo_adjunto.write_bytes(b"contenido original")
    ruta_db, ruta_configuracion = _crear_estado_configuracion(
        directorio_configuracion,
        adjuntos,
    )

    ruta_respaldo = tmp_path / "cronos.cronos.zip"
    crear_respaldo(ruta_db, ruta_configuracion, ruta_respaldo, adjuntos)

    with sqlite3.connect(ruta_db) as db:
        db.execute("INSERT INTO Actividad (titulo) VALUES ('Actividad posterior')")
    archivo_adjunto.write_bytes(b"contenido posterior")

    respaldo_previo = preparar_restauracion(
        ruta_respaldo,
        directorio_configuracion,
        adjuntos,
        adjuntos,
    )

    assert respaldo_previo.is_file()
    assert aplicar_restauracion_pendiente(directorio_configuracion)
    assert not aplicar_restauracion_pendiente(directorio_configuracion)

    with sqlite3.connect(ruta_db) as db:
        actividades = db.execute("SELECT titulo FROM Actividad ORDER BY id").fetchall()
    assert actividades == [("Actividad inicial",)]
    assert archivo_adjunto.read_bytes() == b"contenido original"

    configuracion = QSettings(
        str(ruta_configuracion),
        QSettings.Format.IniFormat,
    )
    assert configuracion.value("Organizacion/ruta") == str(adjuntos.resolve())
    assert leer_metadatos_respaldo(respaldo_previo)["attachments_included"]


def test_validar_respaldo_rechaza_rutas_inseguras(tmp_path):
    ruta_respaldo = tmp_path / "malicioso.zip"
    with zipfile.ZipFile(ruta_respaldo, "w") as archivo_zip:
        archivo_zip.writestr(
            "attachments/../../fuera.txt",
            "no permitido",
        )

    with pytest.raises(ErrorCopiaSeguridad, match="ruta no permitida"):
        leer_metadatos_respaldo(ruta_respaldo)


def test_crear_respaldo_no_puede_sobrescribir_sus_archivos_origen(tmp_path):
    adjuntos = tmp_path / "adjuntos"
    adjuntos.mkdir()
    ruta_db, ruta_configuracion = _crear_estado_configuracion(
        tmp_path / "config",
        adjuntos,
    )

    with pytest.raises(ErrorCopiaSeguridad, match="no puede reemplazar"):
        crear_respaldo(ruta_db, ruta_configuracion, ruta_db)

    with pytest.raises(ErrorCopiaSeguridad, match="dentro de la carpeta de adjuntos"):
        crear_respaldo(
            ruta_db,
            ruta_configuracion,
            adjuntos / "respaldo.zip",
            adjuntos,
        )

    with sqlite3.connect(ruta_db) as db:
        assert db.execute("SELECT COUNT(*) FROM Actividad").fetchone()[0] == 1


def test_crear_respaldo_omite_adjuntos_si_no_se_solicitan(tmp_path):
    adjuntos = tmp_path / "adjuntos"
    adjuntos.mkdir()
    (adjuntos / "video.mp4").write_bytes(b"video")
    ruta_db, ruta_configuracion = _crear_estado_configuracion(
        tmp_path / "config",
        adjuntos,
    )
    ruta_respaldo = tmp_path / "sin_adjuntos.cronos.zip"

    metadatos = crear_respaldo(ruta_db, ruta_configuracion, ruta_respaldo)

    assert not metadatos["attachments_included"]
    with zipfile.ZipFile(ruta_respaldo) as archivo_zip:
        assert not any(
            nombre.startswith("attachments/") for nombre in archivo_zip.namelist()
        )
