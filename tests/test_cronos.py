from pathlib import Path

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QMessageBox

from cronos import _verificar_ruta_base_adjuntos


def _guardar_ruta_configuracion(archivo: Path, ruta: str):
    configuracion = QSettings(str(archivo), QSettings.Format.IniFormat)
    configuracion.setValue("Organizacion/ruta", ruta)
    configuracion.sync()


def test_avisa_si_la_carpeta_base_de_adjuntos_no_existe(tmp_path, monkeypatch):
    ruta_configuracion = tmp_path / "crono.ini"
    ruta_ausente = tmp_path / "adjuntos_ausentes"
    _guardar_ruta_configuracion(ruta_configuracion, str(ruta_ausente))
    mensajes = []
    monkeypatch.setattr(
        QMessageBox,
        "warning",
        lambda padre, titulo, mensaje: mensajes.append((titulo, mensaje)),
    )

    _verificar_ruta_base_adjuntos(None, ruta_configuracion)

    assert len(mensajes) == 1
    assert mensajes[0][0] == "Carpeta de adjuntos"
    assert str(ruta_ausente) in mensajes[0][1]


def test_no_avisa_si_la_carpeta_base_de_adjuntos_existe(tmp_path, monkeypatch):
    ruta_configuracion = tmp_path / "crono.ini"
    ruta_adjuntos = tmp_path / "adjuntos"
    ruta_adjuntos.mkdir()
    _guardar_ruta_configuracion(ruta_configuracion, str(ruta_adjuntos))
    mensajes = []
    monkeypatch.setattr(
        QMessageBox,
        "warning",
        lambda padre, titulo, mensaje: mensajes.append((titulo, mensaje)),
    )

    _verificar_ruta_base_adjuntos(None, ruta_configuracion)

    assert mensajes == []
