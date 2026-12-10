import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QFileDialog

from interfaz.pyside6 import mainWindow
from interfaz.pyside6.mainWindow import DialogoOrganizacionArchivos


def test_dialogo_guarda_y_restaura_ruta_de_organizacion(
    tmp_path,
    monkeypatch,
):
    aplicacion = QApplication.instance() or QApplication([])
    ruta_configuracion = tmp_path / "crono.ini"
    ruta_organizacion = tmp_path / "archivos"
    ruta_organizacion.mkdir()
    monkeypatch.setattr(mainWindow, "CONFIG_CRONO", ruta_configuracion)

    dialogo = DialogoOrganizacionArchivos(None)
    dialogo.line_ruta.setText(str(ruta_organizacion))
    dialogo._guardar()

    configuracion = QSettings(
        str(ruta_configuracion),
        QSettings.Format.IniFormat,
    )
    configuracion.sync()
    assert configuracion.value("Organizacion/ruta") == str(ruta_organizacion)

    dialogo_reabierto = DialogoOrganizacionArchivos(None)
    assert dialogo_reabierto.line_ruta.text() == str(ruta_organizacion)

    dialogo.deleteLater()
    dialogo_reabierto.deleteLater()
    del aplicacion


def test_selector_de_carpeta_recuerda_la_ultima_ubicacion(
    tmp_path,
    monkeypatch,
):
    aplicacion = QApplication.instance() or QApplication([])
    ruta_configuracion = tmp_path / "crono.ini"
    ruta_inicial = tmp_path / "inicial"
    ruta_seleccionada = tmp_path / "seleccionada"
    ruta_inicial.mkdir()
    ruta_seleccionada.mkdir()
    monkeypatch.setattr(mainWindow, "CONFIG_CRONO", ruta_configuracion)

    dialogo = DialogoOrganizacionArchivos(None)
    dialogo.line_ruta.setText(str(ruta_inicial))
    directorios_iniciales = []

    def seleccionar_carpeta(_parent, _titulo, directorio, _opciones):
        directorios_iniciales.append(directorio)
        return str(ruta_seleccionada)

    monkeypatch.setattr(
        QFileDialog,
        "getExistingDirectory",
        seleccionar_carpeta,
    )
    dialogo._on_buscar()

    configuracion = QSettings(
        str(ruta_configuracion),
        QSettings.Format.IniFormat,
    )
    assert directorios_iniciales == [str(ruta_inicial)]
    assert configuracion.value(
        mainWindow.CLAVE_UBICACION_CARPETA_ORGANIZACION
    ) == str(ruta_seleccionada)
    assert dialogo.line_ruta.text() == str(ruta_seleccionada)

    dialogo.deleteLater()
    del aplicacion
