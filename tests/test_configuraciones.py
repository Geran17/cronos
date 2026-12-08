import sqlite3
from pathlib import Path

from utilidades import configuraciones


def test_inicializar_configuracion_migra_conteos_en_base_existente(
    tmp_path,
    monkeypatch,
):
    directorio = tmp_path / ".config" / "cronos"
    directorio.mkdir(parents=True)
    ruta_db = directorio / "test_cronos.db"
    ruta_esquema = (
        Path(__file__).resolve().parents[1]
        / "scripts"
        / "estructura_db_singleton_estudiante.sql"
    )

    with sqlite3.connect(ruta_db) as db:
        db.executescript(ruta_esquema.read_text(encoding="utf-8"))
        db.executescript(
            """
            DROP TRIGGER trg_actividad_adjunto_insert;
            DROP TRIGGER trg_actividad_adjunto_delete;
            DROP TRIGGER trg_actividad_adjunto_update;
            ALTER TABLE Actividad DROP COLUMN cantidad_adjuntos;
            INSERT INTO Asignatura (codigo, nombre, credito)
                VALUES ('TEST100', 'Prueba', 3);
            INSERT INTO Inscripcion (id_asignatura)
                VALUES (1);
            INSERT INTO TipoActividad (nombre)
                VALUES ('Tarea');
            INSERT INTO Actividad (id_inscripcion, id_tipoactividad, titulo)
                VALUES (1, 1, 'Actividad migrada');
            INSERT INTO ArchivoAdjunto (ruta_relativa, nombre)
                VALUES ('Prueba/archivo.pdf', 'archivo.pdf');
            INSERT INTO ActividadAdjunto (id_actividad, id_adjunto)
                VALUES (1, 1);
            """
        )

    monkeypatch.setattr(configuraciones, "USER_PATH", tmp_path)
    monkeypatch.setattr(configuraciones, "CONFIG_DIR_APP", None)
    monkeypatch.setattr(configuraciones, "CONFIG_APP", None)
    monkeypatch.setattr(configuraciones, "CONFIG_CRONO", None)
    monkeypatch.setattr(configuraciones, "BASE_DATOS_CRONO", None)

    configuraciones.inicializar_configuracion("Linux")

    with sqlite3.connect(ruta_db) as db:
        cantidad = db.execute(
            "SELECT cantidad_adjuntos FROM Actividad WHERE id_actividad = 1"
        ).fetchone()[0]
        triggers = db.execute(
            "SELECT COUNT(*) FROM sqlite_master "
            "WHERE type = 'trigger' AND name LIKE 'trg_actividad_adjunto_%'"
        ).fetchone()[0]

    assert cantidad == 1
    assert triggers == 3
