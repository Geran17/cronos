import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QApplication, QLabel, QWidget

from interfaz.pyside6 import mainWindow
from interfaz.pyside6.bienvenida import PanelBienvenida
from interfaz.pyside6.mainWindow import DockMenu, MainWindow, TabPrincipal


@pytest.fixture
def aplicacion():
    return QApplication.instance() or QApplication([])


def test_menu_calendarios_contiene_subitems(aplicacion):
    menu = DockMenu(TabPrincipal())

    assert menu.item_calendarios.text(0).strip() == "🗓️ Calendarios"
    assert menu.item_calendarios.childCount() == 2
    assert menu.item_calendario_academico.text(0).strip() == "📚 Calendario Académico"
    assert menu.item_calendario_institucional.text(0).strip() == "🏛️ Calendario Institucional"
    assert menu.item_calendario_academico.data(
        0,
        Qt.ItemDataRole.UserRole,
    ) == {"name": "calendario_academico"}
    assert menu.item_calendario_institucional.data(
        0,
        Qt.ItemDataRole.UserRole,
    ) == {"name": "calendario_institucional"}


def test_subitem_calendario_academico_abre_una_pestana(aplicacion, monkeypatch):
    class VistaCalendario(QWidget):
        pass

    monkeypatch.setattr(mainWindow, "CalendarioAcademico", VistaCalendario)
    tabs = TabPrincipal()
    menu = DockMenu(tabs)

    menu.on_item_clicked(menu.item_calendario_academico, 0)
    menu.on_item_clicked(menu.item_calendario_academico, 0)

    assert tabs.count() == 1
    assert tabs.tabText(0) == "Calendario Académico"


def test_subitem_calendario_institucional_abre_una_pestana(aplicacion, monkeypatch):
    class VistaCalendario(QWidget):
        pass

    monkeypatch.setattr(mainWindow, "CalendarioInstitucional", VistaCalendario)
    tabs = TabPrincipal()
    menu = DockMenu(tabs)

    menu.on_item_clicked(menu.item_calendario_institucional, 0)
    menu.on_item_clicked(menu.item_calendario_institucional, 0)

    assert tabs.count() == 1
    assert tabs.tabText(0) == "Calendario Institucional"


def test_subitem_buscador_adjuntos_abre_una_pestana(aplicacion, monkeypatch):
    class Buscador(QWidget):
        def __init__(self, _conexion):
            super().__init__()

    monkeypatch.setattr(mainWindow, "BuscadorAdjuntos", Buscador)
    monkeypatch.setattr(mainWindow, "obtener_conexion", lambda: object())
    tabs = TabPrincipal()
    menu = DockMenu(tabs)

    menu.on_item_clicked(menu.item_buscador_adjuntos, 0)
    menu.on_item_clicked(menu.item_buscador_adjuntos, 0)

    assert tabs.count() == 1
    assert tabs.tabText(0) == "Buscador de adjuntos"


def test_subitem_bienvenida_abre_una_pestana(aplicacion, monkeypatch):
    class VistaBienvenida(QWidget):
        solicitar_seleccion_estudiante = Signal()
        solicitar_organizacion_archivos = Signal()

    monkeypatch.setattr(mainWindow, "PanelBienvenida", VistaBienvenida)
    tabs = TabPrincipal()
    menu = DockMenu(tabs)

    menu.on_item_clicked(menu.item_bienvenida, 0)
    menu.on_item_clicked(menu.item_bienvenida, 0)

    assert tabs.count() == 1
    assert tabs.tabText(0) == "Bienvenida"

    accesos = []
    monkeypatch.setattr(
        menu,
        "on_item_clicked",
        lambda item, columna: accesos.append(
            (item.data(0, Qt.ItemDataRole.UserRole), columna)
        ),
    )
    bienvenida = tabs.widget(0)
    bienvenida.solicitar_seleccion_estudiante.emit()
    bienvenida.solicitar_organizacion_archivos.emit()
    assert accesos == [
        ({"name": "quien_eres"}, 0),
        ({"name": "organizacion_archivo"}, 0),
    ]


def test_panel_bienvenida_incluye_instrucciones_y_accesos(aplicacion):
    panel = PanelBienvenida()
    textos = [etiqueta.text() for etiqueta in panel.findChildren(QLabel)]
    assert "Organización de archivos y adjuntos" in textos
    assert any("copiarlos para conservar los originales" in texto for texto in textos)

    accesos = []
    panel.solicitar_seleccion_estudiante.connect(
        lambda: accesos.append("estudiante")
    )
    panel.solicitar_organizacion_archivos.connect(
        lambda: accesos.append("archivos")
    )
    panel.boton_seleccionar_estudiante.click()
    panel.boton_organizacion_archivos.click()

    assert accesos == ["estudiante", "archivos"]


def test_ventana_principal_crea_menubar_y_statusbar(
    aplicacion,
    monkeypatch,
    tmp_path,
):
    monkeypatch.setattr(mainWindow, "CONFIG_CRONO", tmp_path / "crono.ini")
    ventana = MainWindow()

    menus = {
        accion.text(): accion.menu()
        for accion in ventana.menuBar().actions()
    }
    assert tuple(menus) == (
        "Inicio",
        "Académicos",
        "Calendarios",
        "Estudiante",
        "Archivos",
        "Configuración",
        "Ver",
    )
    assert {
        accion.text()
        for accion in menus["Inicio"].actions()
    } == {"Bienvenida", "Dashboard"}
    acciones_calendario = {
        accion.text(): accion
        for accion in menus["Calendarios"].actions()
    }
    assert set(acciones_calendario) == {
        "Calendario Académico",
        "Calendario Institucional",
    }

    seleccionadas = []
    monkeypatch.setattr(
        ventana.dock_menu,
        "on_item_clicked",
        lambda item, columna: seleccionadas.append(
            (item.data(0, Qt.ItemDataRole.UserRole), columna)
        ),
    )
    menus["Inicio"].actions()[0].trigger()
    assert seleccionadas == [({"name": "bienvenida"}, 0)]
    acciones_calendario["Calendario Académico"].trigger()
    assert seleccionadas[-1] == ({"name": "calendario_academico"}, 0)

    assert ventana.tab_principal.count() == 1
    assert ventana.tab_principal.tabText(0) == "Bienvenida"
    assert ventana.statusBar().currentMessage() == "Sección: Bienvenida"
    ventana.tab_principal.addTab(QWidget(), "Prueba")
    ventana.tab_principal.setCurrentIndex(1)
    assert ventana.statusBar().currentMessage() == "Sección: Prueba"
    ventana.tab_principal._cerrar_pestana(0)
    ventana.tab_principal._cerrar_pestana(0)
    assert ventana.statusBar().currentMessage() == "Listo"

    ventana.show()
    aplicacion.processEvents()
    accion_panel = menus["Ver"].actions()[0]
    assert accion_panel.text() == "Panel de acciones"
    assert accion_panel.isChecked()
    ventana.dock_menu.close()
    aplicacion.processEvents()
    assert not ventana.dock_menu.isVisible()
    assert not accion_panel.isChecked()
    accion_panel.trigger()
    aplicacion.processEvents()
    assert ventana.dock_menu.isVisible()
    assert accion_panel.isChecked()

    ventana.close()
    ventana.deleteLater()
    aplicacion.processEvents()
