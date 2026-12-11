import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QSettings, Signal
from PySide6.QtWidgets import QApplication, QWidget

from interfaz.pyside6 import mainWindow
from interfaz.pyside6.mainWindow import MainWindow, SitiosWebs
from interfaz.pyside6.sitio_web import normalizar_url_sitio


@pytest.fixture
def aplicacion(monkeypatch):
    monkeypatch.setattr(
        mainWindow,
        "cargar_actividades_por_vencer",
        lambda *_args, **_kwargs: [],
    )
    return QApplication.instance() or QApplication([])


def test_normalizar_url_sitio_acepta_http_y_https():
    url_https = normalizar_url_sitio("https://facultad.example.edu/")
    url_http = normalizar_url_sitio("http://intranet.example.edu")
    assert url_https is not None
    assert url_http is not None
    assert url_https.toString() == "https://facultad.example.edu/"
    assert url_http.toString() == "http://intranet.example.edu"
    assert normalizar_url_sitio("javascript:alert(1)") is None
    assert normalizar_url_sitio("file:///etc/passwd") is None
    assert normalizar_url_sitio("facultad.example.edu") is None


def test_gestor_guarda_y_abre_un_sitio_de_facultad(
    aplicacion,
    monkeypatch,
    tmp_path,
):
    ruta_configuracion = tmp_path / "crono.ini"
    monkeypatch.setattr(mainWindow, "CONFIG_CRONO", ruta_configuracion)
    monkeypatch.setattr(
        SitiosWebs,
        "_cargar_facultades",
        lambda self: self.combo_facultades.addItem(
            "FC - Facultad de Ciencias",
            userData={"sigla": "FC"},
        ),
    )
    gestor = SitiosWebs()
    gestor.line_nombre_sitio.setText("Portal académico")
    gestor.line_url_sitio.setText("https://facultad.example.edu/")
    gestor.on_agregar()

    configuracion = QSettings(
        str(ruta_configuracion),
        QSettings.Format.IniFormat,
    )
    assert configuracion.value("FC/Portal académico") == (
        "https://facultad.example.edu/"
    )
    assert gestor.lista_sitios.count() == 1
    assert gestor.button_abrir.isEnabled()

    gestor.line_nombre_sitio.clear()
    gestor.line_url_sitio.clear()
    gestor.double_click_lista(gestor.lista_sitios.item(0))
    assert gestor.line_nombre_sitio.text() == "Portal académico"
    gestor.line_nombre_sitio.setText("Portal actualizado")
    gestor.line_url_sitio.setText("https://facultad.example.edu/actualizado")
    gestor.on_agregar()
    assert configuracion.value("FC/Portal académico") is None
    assert configuracion.value("FC/Portal actualizado") == (
        "https://facultad.example.edu/actualizado"
    )

    sitios_abiertos = []
    gestor.solicitar_abrir_sitio.connect(
        lambda sigla, nombre, url: sitios_abiertos.append((sigla, nombre, url))
    )
    gestor.button_abrir.click()
    assert sitios_abiertos == [
        (
            "FC",
            "Portal actualizado",
            "https://facultad.example.edu/actualizado",
        )
    ]


def test_gestor_rechaza_url_no_web(aplicacion, monkeypatch, tmp_path):
    monkeypatch.setattr(mainWindow, "CONFIG_CRONO", tmp_path / "crono.ini")
    monkeypatch.setattr(
        SitiosWebs,
        "_cargar_facultades",
        lambda self: self.combo_facultades.addItem(
            "FC - Facultad de Ciencias",
            userData={"sigla": "FC"},
        ),
    )
    advertencias = []
    monkeypatch.setattr(
        mainWindow.QMessageBox,
        "warning",
        lambda *args: advertencias.append(args),
    )
    gestor = SitiosWebs()
    gestor.line_nombre_sitio.setText("Portal")
    gestor.line_url_sitio.setText("javascript:alert(1)")
    gestor.on_agregar()

    configuracion = QSettings(
        str(tmp_path / "crono.ini"),
        QSettings.Format.IniFormat,
    )
    assert configuracion.value("FC/Portal") is None
    assert advertencias


def test_main_window_abre_en_navegador_predeterminado(
    aplicacion,
    monkeypatch,
    tmp_path,
):
    monkeypatch.setattr(mainWindow, "CONFIG_CRONO", tmp_path / "crono.ini")
    enlaces_abiertos = []
    monkeypatch.setattr(
        mainWindow.webbrowser,
        "open",
        lambda url, new=0: enlaces_abiertos.append((url, new)) or True,
    )
    ventana = MainWindow()

    ventana._abrir_sitio_web("FC", "Portal", "https://facultad.example.edu")
    assert enlaces_abiertos == [("https://facultad.example.edu", 2)]
    assert ventana.tab_principal.count() == 1
    assert ventana.tab_principal.tabText(0) == "Bienvenida"

    ventana.close()
    ventana.deleteLater()


def test_main_window_informa_si_no_puede_abrir_el_enlace(
    aplicacion,
    monkeypatch,
    tmp_path,
):
    monkeypatch.setattr(mainWindow, "CONFIG_CRONO", tmp_path / "crono.ini")
    advertencias = []
    monkeypatch.setattr(
        mainWindow.webbrowser,
        "open",
        lambda _url, new=0: False,
    )
    monkeypatch.setattr(
        mainWindow.QMessageBox,
        "warning",
        lambda *args: advertencias.append(args),
    )
    ventana = MainWindow()

    ventana._abrir_sitio_web("FC", "Portal", "https://facultad.example.edu")

    assert advertencias
    ventana.close()
    ventana.deleteLater()


def test_gestor_reenvia_solicitud_de_apertura_a_la_ventana(
    aplicacion,
    monkeypatch,
    tmp_path,
):
    class GestorSitiosFalso(QWidget):
        solicitar_abrir_sitio = Signal(str, str, str)

        def __init__(self):
            super().__init__()

    monkeypatch.setattr(mainWindow, "CONFIG_CRONO", tmp_path / "crono.ini")
    monkeypatch.setattr(mainWindow, "SitiosWebs", GestorSitiosFalso)
    enlaces_abiertos = []
    monkeypatch.setattr(
        mainWindow.webbrowser,
        "open",
        lambda url, new=0: enlaces_abiertos.append((url, new)) or True,
    )
    ventana = MainWindow()

    ventana.dock_menu.on_item_clicked(ventana.dock_menu.item_webs, 0)
    gestor = ventana.dock_menu.dialogo_webs
    gestor.solicitar_abrir_sitio.emit(
        "FC",
        "Portal",
        "https://facultad.example.edu",
    )
    gestor.close()

    assert enlaces_abiertos == [("https://facultad.example.edu", 2)]
    assert ventana.tab_principal.count() == 1
    assert ventana.tab_principal.tabText(0) == "Bienvenida"

    ventana.close()
    ventana.deleteLater()
    aplicacion.processEvents()
