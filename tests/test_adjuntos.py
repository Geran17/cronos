import os
from pathlib import Path
from uuid import uuid4

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtSql import QSqlDatabase
from PySide6.QtWidgets import QApplication, QMessageBox

from interfaz.pyside6 import adjuntos
from interfaz.pyside6.adjuntos import DialogoAdjuntos, RepositorioAdjuntos


@pytest.fixture
def entorno_adjuntos(tmp_path, monkeypatch):
    aplicacion = QApplication.instance() or QApplication([])
    ruta_db = tmp_path / "adjuntos.db"
    nombre_conexion = f"adjuntos-test-{uuid4()}"
    conexion = QSqlDatabase.addDatabase("QSQLITE", nombre_conexion)
    conexion.setDatabaseName(str(ruta_db))
    assert conexion.open(), conexion.lastError().text()

    for sql in (
        "CREATE TABLE Actividad (id_actividad INTEGER PRIMARY KEY)",
        "CREATE TABLE ArchivoAdjunto ("
        "id_adjunto INTEGER PRIMARY KEY AUTOINCREMENT, "
        "ruta_relativa TEXT NOT NULL UNIQUE, nombre TEXT NOT NULL)",
        "CREATE TABLE ActividadAdjunto ("
        "id_actividad INTEGER NOT NULL, id_adjunto INTEGER NOT NULL, "
        "comentario TEXT NOT NULL DEFAULT '', "
        "PRIMARY KEY (id_actividad, id_adjunto))",
        "INSERT INTO Actividad (id_actividad) VALUES (1), (2), (3)",
    ):
        consulta = adjuntos.QSqlQuery(conexion)
        assert consulta.exec(sql), consulta.lastError().text()

    directorio_base = tmp_path / "archivos"
    ruta_configuracion = tmp_path / "crono.ini"
    configuracion = QSettings(str(ruta_configuracion), QSettings.Format.IniFormat)
    configuracion.setValue("Organizacion/ruta", str(directorio_base))
    configuracion.sync()
    monkeypatch.setattr(adjuntos, "CONFIG_CRONO", ruta_configuracion)
    monkeypatch.setattr(
        adjuntos.auxiliares,
        "generar_rutas_actividad",
        lambda _id: [Path("Carrera/2026/Periodo/Actividad")],
    )

    repositorio = RepositorioAdjuntos(conexion, directorio_base)
    yield conexion, repositorio, directorio_base, aplicacion

    conexion.close()


def test_agregar_copia_el_archivo_a_la_ruta_generada_y_registra_asociacion(
    entorno_adjuntos,
    tmp_path,
):
    _, repositorio, directorio_base, _ = entorno_adjuntos
    origen = tmp_path / "material.pdf"
    origen.write_bytes(b"contenido")

    id_adjunto = repositorio.agregar(1, origen)

    adjuntos_actividad = repositorio.listar(1)
    assert len(adjuntos_actividad) == 1
    assert adjuntos_actividad[0]["id"] == id_adjunto
    assert adjuntos_actividad[0]["ruta_relativa"] == (
        "Carrera/2026/Periodo/Actividad/material.pdf"
    )
    assert (directorio_base / adjuntos_actividad[0]["ruta_relativa"]).read_bytes() == b"contenido"
    assert repositorio.listar(2) == []


def test_agregar_mueve_archivo_si_el_usuario_elige_mover(
    entorno_adjuntos,
    tmp_path,
):
    _, repositorio, directorio_base, _ = entorno_adjuntos
    origen = tmp_path / "mover.pdf"
    origen.write_bytes(b"contenido")

    id_adjunto = repositorio.agregar(1, origen, mover=True)

    ruta_archivo = directorio_base / repositorio.listar(1)[0]["ruta_relativa"]
    assert id_adjunto == repositorio.listar(1)[0]["id"]
    assert not origen.exists()
    assert ruta_archivo.read_bytes() == b"contenido"


def test_agregar_registra_en_sitio_si_ya_esta_en_la_carpeta_de_actividad(
    entorno_adjuntos,
):
    _, repositorio, directorio_base, _ = entorno_adjuntos
    carpeta = directorio_base / "Carrera/2026/Periodo/Actividad"
    carpeta.mkdir(parents=True)
    archivo = carpeta / "existente.txt"
    archivo.write_text("contenido", encoding="utf-8")

    repositorio.agregar(1, archivo)

    assert repositorio.listar(1)[0]["ruta_relativa"] == (
        "Carrera/2026/Periodo/Actividad/existente.txt"
    )
    assert list(directorio_base.rglob("existente.txt")) == [archivo]


def test_clonar_comparte_el_mismo_archivo_y_guarda_comentario_por_actividad(
    entorno_adjuntos,
    tmp_path,
):
    _, repositorio, directorio_base, _ = entorno_adjuntos
    origen = tmp_path / "apunte.txt"
    origen.write_text("texto", encoding="utf-8")
    id_adjunto = repositorio.agregar(1, origen)
    ruta_archivo = directorio_base / repositorio.listar(1)[0]["ruta_relativa"]

    repositorio.clonar(id_adjunto, [2, 3])
    repositorio.guardar_comentario(1, id_adjunto, "Comentario de origen")
    repositorio.guardar_comentario(2, id_adjunto, "Comentario distinto")

    assert [fila["id"] for fila in repositorio.listar(1)] == [id_adjunto]
    assert repositorio.listar(1)[0]["comentario"] == "Comentario de origen"
    assert repositorio.listar(2)[0]["comentario"] == "Comentario distinto"
    assert repositorio.listar(3)[0]["ruta_relativa"] == repositorio.listar(1)[0]["ruta_relativa"]
    assert ruta_archivo.read_text(encoding="utf-8") == "texto"
    assert len(list(directorio_base.rglob("apunte.txt"))) == 1


def test_sincronizar_ruta_mueve_el_adjunto_exclusivo_a_la_nueva_estructura(
    entorno_adjuntos,
    tmp_path,
    monkeypatch,
):
    _, repositorio, directorio_base, _ = entorno_adjuntos
    origen = tmp_path / "material.pdf"
    origen.write_bytes(b"contenido")
    repositorio.agregar(1, origen)
    ruta_original = directorio_base / repositorio.listar(1)[0]["ruta_relativa"]
    monkeypatch.setattr(
        adjuntos.auxiliares,
        "generar_rutas_actividad",
        lambda _id: [Path("Nueva/Carrera/Asignatura/Tipo/Actividad")],
    )
    ruta_ocupada = (
        directorio_base
        / "Nueva/Carrera/Asignatura/Tipo/Actividad/material.pdf"
    )
    ruta_ocupada.parent.mkdir(parents=True)
    ruta_ocupada.write_bytes(b"otro archivo")

    repositorio.sincronizar_ruta_actividad(1)

    adjunto = repositorio.listar(1)[0]
    ruta_nueva = directorio_base / adjunto["ruta_relativa"]
    assert adjunto["ruta_relativa"] == (
        "Nueva/Carrera/Asignatura/Tipo/Actividad/material (2).pdf"
    )
    assert ruta_nueva.read_bytes() == b"contenido"
    assert ruta_ocupada.read_bytes() == b"otro archivo"
    assert not ruta_original.exists()


def test_sincronizar_ruta_separa_la_asociacion_compartida_sin_mover_el_original(
    entorno_adjuntos,
    tmp_path,
    monkeypatch,
):
    _, repositorio, directorio_base, _ = entorno_adjuntos
    origen = tmp_path / "compartido.txt"
    origen.write_text("contenido", encoding="utf-8")
    id_adjunto = repositorio.agregar(1, origen)
    repositorio.clonar(id_adjunto, [2])
    ruta_original = directorio_base / repositorio.listar(1)[0]["ruta_relativa"]
    monkeypatch.setattr(
        adjuntos.auxiliares,
        "generar_rutas_actividad",
        lambda id_actividad: [
            Path(
                "Nueva/Estructura/Actividad"
                if id_actividad == 1
                else "Carrera/2026/Periodo/Actividad"
            )
        ],
    )

    repositorio.sincronizar_ruta_actividad(1)

    adjunto_nuevo = repositorio.listar(1)[0]
    adjunto_original = repositorio.listar(2)[0]
    ruta_nueva = directorio_base / adjunto_nuevo["ruta_relativa"]
    assert adjunto_nuevo["id"] != id_adjunto
    assert adjunto_nuevo["ruta_relativa"] == (
        "Nueva/Estructura/Actividad/compartido.txt"
    )
    assert adjunto_original["id"] == id_adjunto
    assert adjunto_original["ruta_relativa"] == (
        "Carrera/2026/Periodo/Actividad/compartido.txt"
    )
    assert ruta_nueva.read_text(encoding="utf-8") == "contenido"
    assert ruta_original.read_text(encoding="utf-8") == "contenido"


def test_renombrar_actualiza_archivo_compartido_en_todas_las_actividades(
    entorno_adjuntos,
    tmp_path,
):
    _, repositorio, directorio_base, _ = entorno_adjuntos
    origen = tmp_path / "original.txt"
    origen.write_text("datos", encoding="utf-8")
    id_adjunto = repositorio.agregar(1, origen)
    repositorio.clonar(id_adjunto, [2])

    repositorio.renombrar(id_adjunto, "renombrado.txt")

    adjunto_1 = repositorio.listar(1)[0]
    adjunto_2 = repositorio.listar(2)[0]
    assert adjunto_1["nombre"] == adjunto_2["nombre"] == "renombrado.txt"
    assert adjunto_1["ruta_relativa"] == adjunto_2["ruta_relativa"]
    assert (directorio_base / adjunto_1["ruta_relativa"]).read_text(encoding="utf-8") == "datos"
    assert not (directorio_base / "Carrera/2026/Periodo/Actividad/original.txt").exists()


def test_eliminar_asociacion_conserva_archivo_compartido_y_borra_el_ultimo(
    entorno_adjuntos,
    tmp_path,
):
    _, repositorio, directorio_base, _ = entorno_adjuntos
    origen = tmp_path / "compartido.txt"
    origen.write_text("datos", encoding="utf-8")
    id_adjunto = repositorio.agregar(1, origen)
    repositorio.clonar(id_adjunto, [2])
    ruta_archivo = directorio_base / repositorio.listar(1)[0]["ruta_relativa"]

    repositorio.eliminar_asociacion(1, id_adjunto)
    assert repositorio.listar(1) == []
    assert repositorio.listar(2)
    assert ruta_archivo.exists()

    repositorio.eliminar_asociacion(2, id_adjunto)
    assert repositorio.listar(2) == []
    assert not ruta_archivo.exists()


def test_copiar_archivo_a_otra_carpeta_no_cambia_asociaciones(
    entorno_adjuntos,
    tmp_path,
):
    _, repositorio, _, _ = entorno_adjuntos
    origen = tmp_path / "copia.txt"
    origen.write_text("contenido", encoding="utf-8")
    id_adjunto = repositorio.agregar(1, origen)
    destino = tmp_path / "exportados"

    copia = repositorio.copiar_a(id_adjunto, destino)

    assert copia.read_text(encoding="utf-8") == "contenido"
    assert len(repositorio.listar(1)) == 1


def test_localizar_archivo_movido_lo_reubica_y_actualiza_la_ruta_compartida(
    entorno_adjuntos,
    tmp_path,
):
    _, repositorio, directorio_base, _ = entorno_adjuntos
    origen = tmp_path / "inicial.txt"
    origen.write_text("contenido", encoding="utf-8")
    id_adjunto = repositorio.agregar(1, origen)
    repositorio.clonar(id_adjunto, [2])
    ruta_original = directorio_base / repositorio.listar(1)[0]["ruta_relativa"]
    ruta_movida = tmp_path / "movidos" / "renombrado.txt"
    ruta_movida.parent.mkdir()
    ruta_original.rename(ruta_movida)

    repositorio.localizar(id_adjunto, ruta_movida)

    adjunto_1 = repositorio.listar(1)[0]
    adjunto_2 = repositorio.listar(2)[0]
    assert adjunto_1["nombre"] == adjunto_2["nombre"] == "renombrado.txt"
    assert adjunto_1["ruta_relativa"] == adjunto_2["ruta_relativa"]
    assert (directorio_base / adjunto_1["ruta_relativa"]).read_text(
        encoding="utf-8"
    ) == "contenido"
    assert not ruta_movida.exists()


def test_dialogo_muestra_adjunto_de_la_actividad_seleccionada(
    entorno_adjuntos,
    tmp_path,
    monkeypatch,
):
    conexion, repositorio, directorio_base, _ = entorno_adjuntos
    origen = tmp_path / "tarea.doc"
    origen.write_text("documento", encoding="utf-8")
    repositorio.agregar(1, origen)
    repositorio.agregar(2, origen)

    dialogo = DialogoAdjuntos(
        conexion,
        [
            {"id": 1, "titulo": "Actividad uno"},
            {"id": 2, "titulo": "Actividad dos"},
        ],
    )
    assert dialogo.tabla.rowCount() == 1
    assert dialogo.tabla.item(0, 0).text() == "tarea.doc"

    dialogo.botones_actividad[2].setChecked(True)
    assert dialogo.tabla.rowCount() == 1
    assert dialogo.tabla.item(0, 0).text() == "tarea (2).doc"

    ruta_registrada = directorio_base / dialogo.tabla.item(0, 2).text()
    ruta_movida = tmp_path / "movidos" / ruta_registrada.name
    ruta_movida.parent.mkdir()
    ruta_registrada.rename(ruta_movida)
    dialogo._cargar_adjuntos(2)
    dialogo.tabla.selectRow(0)
    assert dialogo.boton_localizar.isEnabled()
    assert not dialogo.boton_abrir.isEnabled()
    monkeypatch.setattr(
        adjuntos.QFileDialog,
        "getOpenFileName",
        lambda *_args: (str(ruta_movida), ""),
    )
    dialogo._localizar()
    assert not ruta_movida.exists()
    assert (directorio_base / dialogo.tabla.item(0, 2).text()).is_file()
    configuracion = QSettings(
        str(tmp_path / "crono.ini"),
        QSettings.Format.IniFormat,
    )
    assert configuracion.value(adjuntos.CLAVE_ULTIMA_UBICACION_ADJUNTOS) == str(
        ruta_movida.parent
    )


def test_dialogo_abre_adjunto_con_la_aplicacion_predeterminada(
    entorno_adjuntos,
    tmp_path,
    monkeypatch,
):
    conexion, repositorio, directorio_base, _ = entorno_adjuntos
    origen = tmp_path / "documento para abrir.txt"
    origen.write_text("contenido", encoding="utf-8")
    repositorio.agregar(1, origen)
    dialogo = DialogoAdjuntos(conexion, [{"id": 1, "titulo": "Actividad"}])
    dialogo.tabla.selectRow(0)
    assert dialogo.boton_abrir.isEnabled()
    urls_abiertas = []
    monkeypatch.setattr(
        adjuntos.QDesktopServices,
        "openUrl",
        lambda url: urls_abiertas.append(url) or True,
    )

    dialogo._abrir()

    assert len(urls_abiertas) == 1
    assert urls_abiertas[0].toLocalFile() == str(
        directorio_base / dialogo.tabla.item(0, 2).text()
    )


def test_selector_archivos_recuerda_la_ultima_ubicacion(
    entorno_adjuntos,
    tmp_path,
    monkeypatch,
):
    conexion, _, directorio_base, _ = entorno_adjuntos
    ruta_configuracion = tmp_path / "crono.ini"
    ubicacion_previa = tmp_path / "documentos-previos"
    ubicacion_primera = tmp_path / "documentos-uno"
    ubicacion_segunda = tmp_path / "documentos-dos"
    for directorio in (ubicacion_previa, ubicacion_primera, ubicacion_segunda):
        directorio.mkdir()
    archivo_uno = ubicacion_primera / "uno.pdf"
    archivo_uno.write_bytes(b"uno")
    archivo_dos = ubicacion_segunda / "dos.pdf"
    archivo_dos.write_bytes(b"dos")

    configuracion = QSettings(str(ruta_configuracion), QSettings.Format.IniFormat)
    configuracion.setValue("Organizacion/ruta", str(directorio_base))
    configuracion.setValue(
        adjuntos.CLAVE_ULTIMA_UBICACION_ADJUNTOS,
        str(ubicacion_previa),
    )
    configuracion.sync()

    dialogo = DialogoAdjuntos(conexion, [{"id": 1, "titulo": "Actividad"}])
    ubicaciones_iniciales = []
    archivos_seleccionados = [archivo_uno, archivo_dos]

    def seleccionar_archivos(_dialogo, _titulo, directorio_inicial):
        ubicaciones_iniciales.append(directorio_inicial)
        archivo = archivos_seleccionados.pop(0)
        return [str(archivo)], ""

    monkeypatch.setattr(
        adjuntos.QFileDialog,
        "getOpenFileNames",
        seleccionar_archivos,
    )
    monkeypatch.setattr(QMessageBox, "exec", lambda _self: 0)
    monkeypatch.setattr(
        QMessageBox,
        "clickedButton",
        lambda self: self.buttons()[0],
    )

    dialogo._agregar()
    assert ubicaciones_iniciales == [str(ubicacion_previa)]
    assert configuracion.value(adjuntos.CLAVE_ULTIMA_UBICACION_ADJUNTOS) == str(
        ubicacion_primera
    )

    dialogo._agregar()
    assert ubicaciones_iniciales == [
        str(ubicacion_previa),
        str(ubicacion_primera),
    ]
    assert configuracion.value(adjuntos.CLAVE_ULTIMA_UBICACION_ADJUNTOS) == str(
        ubicacion_segunda
    )
