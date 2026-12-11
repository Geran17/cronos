import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QEvent, QSettings, Qt
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QMessageBox

from interfaz.pyside6 import persistencia_dialogos
from interfaz.pyside6.persistencia_dialogos import PersistenciaGeometriaDialogos


@pytest.fixture
def aplicacion():
    return QApplication.instance() or QApplication([])


def test_restaura_y_guarda_geometria_de_dialogos(tmp_path, monkeypatch, aplicacion):
    ruta_configuracion = tmp_path / "crono.ini"
    monkeypatch.setattr(persistencia_dialogos, "CONFIG_CRONO", ruta_configuracion)
    persistencia = PersistenciaGeometriaDialogos()
    clave = persistencia._clave(QDialog())
    configuracion = QSettings(
        str(ruta_configuracion),
        QSettings.Format.IniFormat,
    )

    original = QDialog()
    original.resize(420, 310)
    configuracion.setValue(clave, original.saveGeometry())
    configuracion.sync()

    dialogo = QDialog()
    dialogo.setWindowModality(Qt.WindowModality.ApplicationModal)
    persistencia.eventFilter(dialogo, QEvent(QEvent.Type.Show))
    assert dialogo.size() == original.size()

    dialogo.resize(500, 360)
    persistencia.eventFilter(dialogo, QEvent(QEvent.Type.Resize))
    persistencia.eventFilter(dialogo, QEvent(QEvent.Type.Close))
    configuracion.sync()

    otro_dialogo = QDialog()
    otro_dialogo.setWindowModality(Qt.WindowModality.ApplicationModal)
    persistencia.eventFilter(otro_dialogo, QEvent(QEvent.Type.Show))
    assert otro_dialogo.size() == dialogo.size()
    assert not persistencia._es_dialogo_persistible(QFileDialog())
    assert not persistencia._es_dialogo_persistible(QMessageBox())

    original.deleteLater()
    dialogo.deleteLater()
    otro_dialogo.deleteLater()
    persistencia.deleteLater()
    aplicacion.processEvents()


def test_elimina_geometria_invalida_tras_fallar_la_restauracion(
    tmp_path,
    monkeypatch,
    aplicacion,
    caplog,
):
    ruta_configuracion = tmp_path / "crono.ini"
    monkeypatch.setattr(persistencia_dialogos, "CONFIG_CRONO", ruta_configuracion)
    persistencia = PersistenciaGeometriaDialogos()
    dialogo = QDialog()
    clave = persistencia._clave(dialogo)
    persistencia.configuracion.setValue(clave, b"geometria-invalida")
    persistencia.configuracion.sync()

    persistencia._restaurar(dialogo, clave)

    assert not persistencia.configuracion.contains(clave)
    assert f"No se pudo restaurar la geometría del diálogo {clave}" in caplog.text

    dialogo.deleteLater()
    persistencia.deleteLater()
    aplicacion.processEvents()
